"""Сотрудники: карточка, портфолио, паспорт (шифр + журнал просмотров), файлы, фото."""

from dataclasses import dataclass
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy import select

from src.account.models.user_model import UserORM
from src.account.schemas.user_schema import (
    CurrentUserDTO,
    UserRequestAddDTO,
    UserRoleAssignDTO,
)
from src.account.services.user_service import UserService
from src.act.enums import ContractStatus
from src.act.models.act_model import ContractORM
from src.common.responses.exceptions import (
    HrContractNotFoundException,
    HrContractOwnerMismatchException,
    HrDepartmentNotFoundException,
    HrEmployeeFileNotFoundException,
    HrEmployeeNotFoundException,
    HrEmployeePinflRequiredException,
    HrEmployeePinflTakenException,
    HrEmployeeUserNotFoundException,
    HrEmployeeUserTakenException,
    HrInvalidFileException,
    HrPositionNotFoundException,
    HrRoleActiveContractException,
)
from src.common.validators import ensure_valid_pinfl
from src.hr.enums import EmployeeFileCategory, EmployeeKind, EmployeeStatus, HrAuditAction
from src.hr.mappers import HrAuditLogMapper, HrEmployeeFileMapper, HrEmployeeMapper
from src.hr.models.hr_model import (
    HrAuditLogORM,
    HrDepartmentORM,
    HrEmployeeFileORM,
    HrEmployeeORM,
    HrEmployeePassportORM,
    HrPositionORM,
)
from src.hr.schemas.hr_schema import (
    EmployeeCreateDTO,
    EmployeeDTO,
    EmployeeFileDTO,
    EmployeeUpdateDTO,
    PassportDTO,
    PassportMaskedDTO,
    PassportUpdateDTO,
    PortfolioDTO,
)
from src.hr.services import crypto
from src.hr.storage import IMAGE_TYPES, HrFileStorage, read_checked
from src.rbac.permissions import Action, Module, RoleCode, permission_code
from src.utils.base_service import BaseService

ENTITY = "employee"


@dataclass(frozen=True)
class FileToSend:
    path: Path
    content_type: str
    file_name: str


class HrEmployeeService(BaseService):
    storage = HrFileStorage()

    # ---------- журнал ----------

    def _audit(
        self,
        user: CurrentUserDTO,
        action: HrAuditAction,
        entity_id: int | None,
        ip: str | None = None,
        details: str | None = None,
        entity: str = ENTITY,
    ) -> None:
        self.db.session.add(
            HrAuditLogORM(
                user_id=user.id,
                action=action,
                entity=entity,
                entity_id=entity_id,
                details=details[:500] if details else None,
                ip=ip,
            )
        )

    async def audit_log(self, employee_id: int, page: int, per_page: int | None) -> dict:
        await self._get(employee_id)
        stmt = self.db.hr_audit.list_stmt(entity=ENTITY, entity_id=employee_id)
        return await self.db.hr_audit.paginate(
            stmt, page, per_page, HrAuditLogMapper.map_to_domain_entity
        )

    # ---------- карточка ----------

    async def get_list(
        self,
        page: int,
        per_page: int | None,
        kind: EmployeeKind | None = None,
        status: EmployeeStatus | None = None,
        department_id: int | None = None,
        q: str | None = None,
    ) -> dict:
        stmt = self.db.hr_employee.list_stmt(kind, status, department_id, q)
        return await self.db.hr_employee.paginate(
            stmt, page, per_page, HrEmployeeMapper.map_to_list_item
        )

    async def get_detail(self, employee_id: int) -> EmployeeDTO:
        return HrEmployeeMapper.map_to_domain_entity(await self._get(employee_id))

    async def get_portfolio(self, user: CurrentUserDTO, employee_id: int) -> PortfolioDTO:
        employee = await self._get(employee_id)
        passport = None
        if user.has_permission(permission_code(Module.HR_PII, Action.READ)):
            passport = self._masked_passport(employee.passport)
        files = None
        if user.has_permission(permission_code(Module.HR_FILES, Action.READ)):
            files = [HrEmployeeFileMapper.map_to_domain_entity(f) for f in employee.files]
        return PortfolioDTO(
            employee=HrEmployeeMapper.map_to_domain_entity(employee), passport=passport, files=files
        )

    async def create(
        self, user: CurrentUserDTO, data: EmployeeCreateDTO, ip: str | None = None
    ) -> EmployeeDTO:
        values = data.model_dump(exclude_none=True, mode="python")
        await self._validate_refs(values)
        employee = HrEmployeeORM(**self._json_ready(values))
        employee.created_by_id = user.id
        employee.updated_by_id = user.id
        self.db.session.add(employee)
        await self.db.flush()
        self._audit(user, HrAuditAction.EMPLOYEE_CREATE, employee.id, ip, employee.full_name)
        await self.db.commit()
        return await self.get_detail(employee.id)

    async def update(
        self, user: CurrentUserDTO, employee_id: int, data: EmployeeUpdateDTO, ip: str | None = None
    ) -> EmployeeDTO:
        employee = await self._get(employee_id)
        values = data.model_dump(exclude_unset=True, mode="python")
        for required in ("kind", "full_name", "status"):
            if required in values and values[required] is None:
                values.pop(required)
        await self._validate_refs(values, employee)
        for key, value in self._json_ready(values).items():
            setattr(employee, key, value)
        employee.updated_by_id = user.id
        self._audit(
            user, HrAuditAction.EMPLOYEE_UPDATE, employee_id, ip, ", ".join(sorted(values)) or None
        )
        await self.db.commit()
        return await self.get_detail(employee_id)

    async def delete(self, user: CurrentUserDTO, employee_id: int, ip: str | None = None) -> None:
        employee = await self._get(employee_id)
        self._audit(user, HrAuditAction.EMPLOYEE_DELETE, employee_id, ip, employee.full_name)
        await self.db.session.delete(employee)
        await self.db.commit()
        await self.storage.delete_employee_dir(employee_id)

    async def _ensure_not_active_contractor(self, user_id: int, role_id: int | None) -> None:
        """Исполнитель с действующим договором без роли Ijrochi теряет доступ к своим актам."""
        target = await self.db.user.get_orm_by_id(user_id)
        if target is None or target.role is None or target.role.code != RoleCode.CONTRACTOR:
            return
        if role_id == target.role_id:
            return
        active = await self.db.session.scalar(
            select(ContractORM.id).where(
                ContractORM.contractor_id == user_id,
                ContractORM.status == ContractStatus.ACTIVE,
            )
        )
        if active is not None:
            raise HrRoleActiveContractException()

    async def assign_role(
        self,
        user: CurrentUserDTO,
        employee_id: int,
        role_id: int | None,
        ip: str | None = None,
        force: bool = False,
    ) -> EmployeeDTO:
        """Роль на платформе выдаётся учётке сотрудника. Учётка — привязанная, иначе
        найденная по ПИНФЛ, иначе новая (вход через YIA Portal по ПИНФЛ). Права на
        управление пользователями проверяет UserService."""
        employee = await self._get(employee_id)
        users = UserService(self.db)
        user_id = employee.user_id

        if user_id is None and role_id is None:
            return await self.get_detail(employee_id)

        if user_id is None:
            if not employee.pinfl:
                raise HrEmployeePinflRequiredException()
            existing = await self.db.user.get_orm_by_pinfl(employee.pinfl)
            if existing is not None:
                other = await self.db.hr_employee.get_by_user(existing.id)
                if other is not None and other.id != employee.id:
                    raise HrEmployeeUserTakenException()
                user_id = existing.id
                if not force:
                    await self._ensure_not_active_contractor(user_id, role_id)
            else:
                created = await users.add_user(
                    UserRequestAddDTO(
                        username=f"xodim.{employee.pinfl}",
                        pinfl=employee.pinfl,
                        role_id=role_id,
                        full_name=employee.full_name,
                    ),
                    user,
                )
                employee = await self._get(employee_id)
                employee.user_id = created.id
                employee.updated_by_id = user.id
                self._audit(user, HrAuditAction.EMPLOYEE_UPDATE, employee_id, ip, "role")
                await self.db.commit()
                return await self.get_detail(employee_id)
            employee.user_id = user_id
        elif not force:
            await self._ensure_not_active_contractor(user_id, role_id)

        employee.updated_by_id = user.id
        self._audit(user, HrAuditAction.EMPLOYEE_UPDATE, employee_id, ip, "role")
        # assign_role проверяет права и сохраняет всё одной транзакцией.
        await users.assign_role(user_id, UserRoleAssignDTO(role_id=role_id), user)
        return await self.get_detail(employee_id)

    async def _get(self, employee_id: int) -> HrEmployeeORM:
        employee = await self.db.hr_employee.get_orm(employee_id)
        if employee is None:
            raise HrEmployeeNotFoundException()
        return employee

    @staticmethod
    def _json_ready(values: dict) -> dict:
        """Объективка — списки моделей Pydantic: в JSONB пишутся как dict."""
        for key in ("education", "experience", "languages"):
            if values.get(key) is not None:
                values[key] = [
                    item.model_dump(mode="json") if hasattr(item, "model_dump") else item
                    for item in values[key]
                ]
        return values

    async def _validate_refs(self, values: dict, employee: HrEmployeeORM | None = None) -> None:
        session = self.db.session
        if values.get("department_id") is not None and (
            await session.get(HrDepartmentORM, values["department_id"]) is None
        ):
            raise HrDepartmentNotFoundException()
        if values.get("position_id") is not None and (
            await session.get(HrPositionORM, values["position_id"]) is None
        ):
            raise HrPositionNotFoundException()
        if values.get("contract_id") is not None:
            contract = await session.get(ContractORM, values["contract_id"])
            if contract is None:
                raise HrContractNotFoundException()
            # Договор карточки — договор её учётки: иначе исполнитель не увидит его у себя.
            card_user = values.get("user_id", employee.user_id if employee else None)
            if contract.contractor_id is not None:
                if card_user is None:
                    values["user_id"] = contract.contractor_id
                elif card_user != contract.contractor_id:
                    raise HrContractOwnerMismatchException()
        if values.get("pinfl"):
            ensure_valid_pinfl(values["pinfl"], employee.pinfl if employee else None)
            other = await self.db.hr_employee.get_by_pinfl(values["pinfl"])
            if other is not None and (employee is None or other.id != employee.id):
                raise HrEmployeePinflTakenException()
        if values.get("user_id") is not None:
            if await session.get(UserORM, values["user_id"]) is None:
                raise HrEmployeeUserNotFoundException()
            other = await self.db.hr_employee.get_by_user(values["user_id"])
            if other is not None and (employee is None or other.id != employee.id):
                raise HrEmployeeUserTakenException()

    # ---------- паспорт ----------

    @staticmethod
    def _masked_passport(passport: HrEmployeePassportORM | None) -> PassportMaskedDTO:
        if passport is None or not passport.series_number_enc:
            return PassportMaskedDTO(has_passport=False)
        return PassportMaskedDTO(
            has_passport=True,
            series_number_masked=crypto.mask(crypto.decrypt(passport.series_number_enc)),
            expires_on=passport.expires_on,
        )

    async def get_passport(
        self, user: CurrentUserDTO, employee_id: int, ip: str | None = None
    ) -> PassportDTO:
        employee = await self._get(employee_id)
        passport = employee.passport
        self._audit(user, HrAuditAction.PII_VIEW, employee_id, ip)
        await self.db.commit()
        if passport is None:
            return PassportDTO()
        issued_on = crypto.decrypt(passport.issued_on_enc)
        return PassportDTO(
            series_number=crypto.decrypt(passport.series_number_enc),
            issued_by=crypto.decrypt(passport.issued_by_enc),
            issued_on=issued_on or None,
            expires_on=passport.expires_on,
        )

    async def set_passport(
        self, user: CurrentUserDTO, employee_id: int, data: PassportUpdateDTO, ip: str | None = None
    ) -> PassportMaskedDTO:
        employee = await self._get(employee_id)
        passport = employee.passport or HrEmployeePassportORM(employee_id=employee_id)
        passport.series_number_enc = crypto.encrypt(data.series_number)
        passport.issued_by_enc = crypto.encrypt(data.issued_by)
        passport.issued_on_enc = crypto.encrypt(
            data.issued_on.isoformat() if data.issued_on else None
        )
        passport.expires_on = data.expires_on
        employee.passport = passport
        employee.updated_by_id = user.id
        self._audit(user, HrAuditAction.PII_UPDATE, employee_id, ip)
        await self.db.commit()
        return self._masked_passport(passport)

    # ---------- файлы ----------

    async def list_files(self, employee_id: int) -> list[EmployeeFileDTO]:
        employee = await self._get(employee_id)
        return [HrEmployeeFileMapper.map_to_domain_entity(f) for f in employee.files]

    async def upload_file(
        self,
        user: CurrentUserDTO,
        employee_id: int,
        upload: UploadFile,
        category: EmployeeFileCategory,
        title: str | None,
        ip: str | None = None,
    ) -> EmployeeFileDTO:
        await self._get(employee_id)
        checked = await read_checked(upload)
        path = await self.storage.save(employee_id, checked)
        record = HrEmployeeFileORM(
            employee_id=employee_id,
            category=category,
            title=(title or "").strip()[:255] or Path(checked.file_name).stem,
            file_path=path,
            file_name=checked.file_name,
            content_type=checked.content_type,
            file_size=checked.size,
            sha256=checked.sha256,
            uploaded_by_id=user.id,
        )
        self.db.session.add(record)
        try:
            await self.db.flush()
            self._audit(user, HrAuditAction.FILE_UPLOAD, employee_id, ip, checked.file_name)
            await self.db.commit()
        except Exception:
            await self.storage.delete(path)
            raise
        await self.db.session.refresh(record, ["uploaded_by"])
        return HrEmployeeFileMapper.map_to_domain_entity(record)

    async def file_to_send(
        self, user: CurrentUserDTO, employee_id: int, file_id: int, ip: str | None = None
    ) -> FileToSend:
        record = await self._file(employee_id, file_id)
        path = self.storage.absolute_path(record.file_path)
        if not path.is_file():
            raise HrEmployeeFileNotFoundException("The file is missing on the server")
        self._audit(user, HrAuditAction.FILE_DOWNLOAD, employee_id, ip, record.file_name)
        await self.db.commit()
        return FileToSend(path, record.content_type, record.file_name)

    async def delete_file(
        self, user: CurrentUserDTO, employee_id: int, file_id: int, ip: str | None = None
    ) -> None:
        record = await self._file(employee_id, file_id)
        path = record.file_path
        self._audit(user, HrAuditAction.FILE_DELETE, employee_id, ip, record.file_name)
        await self.db.session.delete(record)
        await self.db.commit()
        await self.storage.delete(path)

    async def _file(self, employee_id: int, file_id: int) -> HrEmployeeFileORM:
        record = await self.db.hr_file.get_orm(employee_id, file_id)
        if record is None:
            raise HrEmployeeFileNotFoundException()
        return record

    # ---------- фото ----------

    async def set_photo(
        self, user: CurrentUserDTO, employee_id: int, upload: UploadFile
    ) -> EmployeeDTO:
        employee = await self._get(employee_id)
        checked = await read_checked(upload, IMAGE_TYPES)
        path = await self.storage.save(employee_id, checked)
        old = employee.photo_path
        employee.photo_path = path
        employee.updated_by_id = user.id
        await self.db.commit()
        await self.storage.delete(old)
        return await self.get_detail(employee_id)

    async def photo_to_send(self, employee_id: int) -> FileToSend:
        employee = await self._get(employee_id)
        if not employee.photo_path:
            raise HrEmployeeFileNotFoundException("The employee has no photo")
        path = self.storage.absolute_path(employee.photo_path)
        if not path.is_file():
            raise HrEmployeeFileNotFoundException("The photo is missing on the server")
        content_type = "image/png" if path.suffix == ".png" else "image/jpeg"
        if content_type not in IMAGE_TYPES:
            raise HrInvalidFileException()
        return FileToSend(path, content_type, f"photo{path.suffix}")

    # ---------- staff.yoshlarfondi.uz ----------

    async def get_by_user(self, user_id: int) -> HrEmployeeORM | None:
        return await self.db.hr_employee.get_by_user(user_id)
