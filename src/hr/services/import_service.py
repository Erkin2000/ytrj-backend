"""Импорт сотрудников из Excel / Word: предпросмотр (ничего не пишет) и загрузка выбранных строк.

Сотрудник ищется по ПИНФЛ: найден — обновляются только заполненные в файле поля, иначе создаётся.
Отделы и должности сопоставляются по названию без учёта регистра; отсутствующие можно создать.
Маълумоти (образование) одной строкой становится записью объективки (заменяет прежнюю).
Паспорт из файла сохраняется только при праве hr_pii.update (шифруется так же, как при вводе).
"""

import re

from fastapi import UploadFile
from pydantic import ValidationError
from sqlalchemy import select

from src.account.schemas.user_schema import CurrentUserDTO
from src.common.responses.exceptions import HrImportTooManyRowsException, PermissionDeniedException
from src.hr.enums import EmployeeStatus, HrAuditAction
from src.hr.models.hr_model import (
    HrAuditLogORM,
    HrDepartmentORM,
    HrEmployeeORM,
    HrEmployeePassportORM,
    HrPositionORM,
)
from src.hr.schemas.hr_schema import (
    ImportCommitDTO,
    ImportMatchDTO,
    ImportPreviewDTO,
    ImportPreviewRowDTO,
    ImportResultDTO,
    ImportRowDTO,
)
from src.hr.services import crypto
from src.hr.services.import_parser import MAX_ROWS, convert_row, read_docx, read_xlsx
from src.hr.storage import DOCX, XLSX, read_checked
from src.rbac.permissions import Action, Module, permission_code
from src.utils.base_service import BaseService

PASSPORT_RE = re.compile(r"^[A-Z]{2}\d{7}$")
# Поля карточки, которые импорт переносит как есть
PLAIN_FIELDS = (
    "full_name",
    "kind",
    "status",
    "pinfl",
    "inn",
    "phone",
    "email",
    "birth_date",
    "gender",
    "address",
    "hire_date",
    "salary",
    "rate",
    "dismissal_date",
    "notes",
)


def _key(name: str | None) -> str:
    return re.sub(r"\s+", " ", (name or "").strip()).lower()


class HrImportService(BaseService):
    async def _ref_maps(self) -> tuple[dict[str, HrDepartmentORM], dict[str, HrPositionORM]]:
        departments = (await self.db.session.scalars(select(HrDepartmentORM))).all()
        positions = (await self.db.session.scalars(select(HrPositionORM))).all()
        return {_key(d.name): d for d in departments}, {_key(p.name): p for p in positions}

    async def _matches(self, pinfls: list[str]) -> dict[str, HrEmployeeORM]:
        if not pinfls:
            return {}
        rows = await self.db.session.scalars(
            select(HrEmployeeORM).where(HrEmployeeORM.pinfl.in_(pinfls))
        )
        return {e.pinfl: e for e in rows.all()}

    # ---------- предпросмотр ----------

    async def preview(self, user: CurrentUserDTO, upload: UploadFile) -> ImportPreviewDTO:
        checked = await read_checked(upload, (XLSX, DOCX))
        reader = read_xlsx if checked.content_type == XLSX else read_docx
        sheet, columns, ignored, data = reader(checked.content)
        if len(data) > MAX_ROWS:
            raise HrImportTooManyRowsException()

        can_pii = user.has_permission(permission_code(Module.HR_PII, Action.UPDATE))
        departments, positions = await self._ref_maps()
        converted = [convert_row(cells, number) for number, cells in data]
        matches = await self._matches([v["pinfl"] for v, _ in converted if v.get("pinfl")])

        rows: list[ImportPreviewRowDTO] = []
        seen_pinfl: dict[str, int] = {}
        new_departments: dict[str, str] = {}
        new_positions: dict[str, str] = {}
        for values, errors in converted:
            warnings: list[str] = []
            pinfl = values.get("pinfl")
            if pinfl and pinfl in seen_pinfl:
                errors.append(f"PINFL repeats row {seen_pinfl[pinfl]}")
            elif pinfl:
                seen_pinfl[pinfl] = values["row"]
            if not pinfl:
                warnings.append("No PINFL: a new employee will be created every time")
            passport = values.get("passport_series_number")
            if passport and not PASSPORT_RE.match(passport):
                errors.append(f"Passport must be 2 letters and 7 digits: {passport}")
            elif passport and not can_pii:
                warnings.append("Passport is ignored: you have no right to enter passport data")
                values.pop("passport_series_number")
            for field, known, new in (
                ("department", departments, new_departments),
                ("position", positions, new_positions),
            ):
                name = values.get(field)
                if name and _key(name) not in known:
                    new.setdefault(_key(name), name)
            try:
                ImportRowDTO(**values)
            except ValidationError as exc:
                errors.extend(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())
            match = matches.get(pinfl) if pinfl else None
            rows.append(
                ImportPreviewRowDTO(
                    **{k: v for k, v in values.items() if k in ImportRowDTO.model_fields},
                    action="skip" if errors else ("update" if match else "create"),
                    match=ImportMatchDTO(employee_id=match.id, full_name=match.full_name)
                    if match
                    else None,
                    errors=errors,
                    warnings=warnings,
                )
            )

        return ImportPreviewDTO(
            source="xlsx" if checked.content_type == XLSX else "docx",
            sheet=sheet,
            columns=columns,
            ignored_columns=ignored,
            rows=rows,
            new_departments=sorted(new_departments.values()),
            new_positions=sorted(new_positions.values()),
        )

    # ---------- загрузка ----------

    async def commit(
        self, user: CurrentUserDTO, data: ImportCommitDTO, ip: str | None = None
    ) -> ImportResultDTO:
        can_update = user.has_permission(permission_code(Module.HR_EMPLOYEES, Action.UPDATE))
        if data.update_existing and not can_update:
            raise PermissionDeniedException("Updating existing employees needs hr_employees.update")
        can_pii = user.has_permission(permission_code(Module.HR_PII, Action.UPDATE))

        departments, positions = await self._ref_maps()
        matches = await self._matches([r.pinfl for r in data.rows if r.pinfl])
        created_departments: list[str] = []
        created_positions: list[str] = []
        skipped: list[dict] = []
        created = updated = 0
        seen: set[str] = set()

        async def resolve(name: str | None, known: dict, model, created_names: list[str]):
            if not name:
                return None, None
            existing = known.get(_key(name))
            if existing is not None:
                return existing, None
            if not data.create_missing_refs:
                return None, f"Not in the directory: {name}"
            item = model(name=name.strip())
            self.db.session.add(item)
            await self.db.flush()
            known[_key(name)] = item
            created_names.append(item.name)
            return item, None

        for row in data.rows:
            errors: list[str] = []
            if not row.full_name:
                errors.append("Full name is empty")
            if row.pinfl:
                if row.pinfl in seen:
                    errors.append("PINFL repeats another row")
                seen.add(row.pinfl)
            passport = (row.passport_series_number or "").upper() or None
            if passport and not PASSPORT_RE.match(passport):
                errors.append("Passport must be 2 letters and 7 digits")
            department, error = await resolve(
                row.department, departments, HrDepartmentORM, created_departments
            )
            if error:
                errors.append(error)
            position, error = await resolve(
                row.position, positions, HrPositionORM, created_positions
            )
            if error:
                errors.append(error)
            if position is not None and department is not None and position.department_id is None:
                position.department_id = department.id

            employee = matches.get(row.pinfl) if row.pinfl else None
            if employee is not None and not data.update_existing:
                errors.append("Already exists (updating is turned off)")
            if errors:
                skipped.append({"row": row.row, "errors": errors})
                continue

            values = {f: getattr(row, f) for f in PLAIN_FIELDS if getattr(row, f) is not None}
            if row.education:
                values["education"] = [{"institution": row.education}]
            if department is not None:
                values["department_id"] = department.id
            if position is not None:
                values["position_id"] = position.id

            if employee is None:
                values.setdefault("kind", data.default_kind)
                values.setdefault("status", EmployeeStatus.ACTIVE)
                employee = HrEmployeeORM(**values, created_by_id=user.id, updated_by_id=user.id)
                self.db.session.add(employee)
                await self.db.flush()
                if row.pinfl:
                    matches[row.pinfl] = employee
                created += 1
                action = HrAuditAction.EMPLOYEE_CREATE
            else:
                for field, value in values.items():
                    setattr(employee, field, value)
                employee.updated_by_id = user.id
                updated += 1
                action = HrAuditAction.EMPLOYEE_UPDATE

            if passport and can_pii:
                record = await self.db.session.scalar(
                    select(HrEmployeePassportORM).where(
                        HrEmployeePassportORM.employee_id == employee.id
                    )
                ) or HrEmployeePassportORM(employee_id=employee.id)
                record.series_number_enc = crypto.encrypt(passport)
                self.db.session.add(record)
                self.db.session.add(
                    HrAuditLogORM(
                        user_id=user.id,
                        action=HrAuditAction.PII_UPDATE,
                        entity="employee",
                        entity_id=employee.id,
                        details="import",
                        ip=ip,
                    )
                )
            self.db.session.add(
                HrAuditLogORM(
                    user_id=user.id,
                    action=action,
                    entity="employee",
                    entity_id=employee.id,
                    details=f"import, row {row.row}",
                    ip=ip,
                )
            )

        await self.db.commit()
        return ImportResultDTO(
            created=created,
            updated=updated,
            skipped=skipped,
            created_departments=created_departments,
            created_positions=created_positions,
        )
