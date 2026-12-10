"""Новый исполнитель с договором ГПД и .docx договора по шаблону Фонда.

Один запрос заводит всё, что нужно исполнителю: учётку с ролью CONTRACTOR (вход через YIA
Portal по ПИНФЛ), карточку ФХШ в кадрах с паспортом (шифр) и договор с задачами приложения.
Учётка и карточка с тем же ПИНФЛ не дублируются, а переиспользуются.
"""

import asyncio
import zipfile
from datetime import date

from fastapi import UploadFile
from sqlalchemy import select

from src.account.models.user_model import UserStatus
from src.account.schemas.user_schema import CurrentUserDTO, UserAddDTO
from src.account.services.user_service import UserService
from src.act.contract_docx import (
    ContractDocData,
    ContractTask,
    parse_contract_docx,
    render_contract_docx,
)
from src.act.models.act_model import ContractORM
from src.act.schemas.act_schema import (
    ContractDocxParsedDTO,
    ContractOnboardDTO,
    ContractOnboardResultDTO,
    ParsedTaskDTO,
)
from src.act.services.contract_service import ContractService
from src.act.text import display_name
from src.common.responses.exceptions import (
    ContractDatesException,
    ContractDocxInvalidException,
    ContractNumberTakenException,
    ContractorPinflStaffException,
)
from src.hr.enums import EmployeeKind, EmployeeStatus, HrAuditAction
from src.hr.models.hr_model import HrAuditLogORM, HrEmployeeORM, HrEmployeePassportORM
from src.hr.services import crypto
from src.rbac.models.role_model import RoleORM
from src.rbac.permissions import RoleCode
from src.utils.base_service import BaseService

DOCX_MAX_BYTES = 5 * 1024 * 1024
DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
# Без этих полей договор не составить: о них говорят в `missing` после разбора файла.
REQUIRED = (
    "full_name",
    "pinfl",
    "passport",
    "passport_issued_by",
    "passport_issued_on",
    "address",
    "phone",
    "number",
    "signed_on",
    "subject",
    "start_date",
    "end_date",
    "amount",
)


class ContractOnboardingService(BaseService):
    # ---------- разбор загруженного договора ----------

    async def parse(self, file: UploadFile) -> ContractDocxParsedDTO:
        content = await file.read(DOCX_MAX_BYTES + 1)
        if len(content) > DOCX_MAX_BYTES or not content.startswith(b"PK"):
            raise ContractDocxInvalidException()
        try:
            parsed = await asyncio.to_thread(parse_contract_docx, content)
        except (zipfile.BadZipFile, KeyError, ValueError) as exc:
            raise ContractDocxInvalidException() from exc

        values = {key: value for key, value in parsed.__dict__.items() if key != "tasks"}
        result = ContractDocxParsedDTO(
            **values,
            tasks=[ParsedTaskDTO(work=t.work, deadline=t.deadline) for t in parsed.tasks],
        )
        result.missing = [key for key in REQUIRED if getattr(result, key) in (None, "")]
        if not result.tasks:
            result.missing.append("tasks")
        if result.pinfl:
            user = await self.db.user.get_orm_by_pinfl(result.pinfl)
            employee = await self.db.hr_employee.get_by_pinfl(result.pinfl)
            result.existing_user_id = user.id if user else None
            result.existing_employee_id = employee.id if employee else None
        return result

    # ---------- исполнитель + договор ----------

    async def onboard(
        self, data: ContractOnboardDTO, actor: CurrentUserDTO, ip: str | None = None
    ) -> ContractOnboardResultDTO:
        if data.end_date < data.start_date:
            raise ContractDatesException()
        if await self.db.contract.number_taken(data.number):
            raise ContractNumberTakenException()
        contracts = ContractService(self.db)
        approver = await contracts._approver(data.approver_id)

        # 1. Учётка исполнителя: та же по ПИНФЛ или новая с ролью CONTRACTOR.
        role = await self.db.session.scalar(
            select(RoleORM).where(RoleORM.code == RoleCode.CONTRACTOR)
        )
        if role is None:
            raise ContractorPinflStaffException("The Contractor role is missing")
        user = await self.db.user.get_orm_by_pinfl(data.pinfl)
        user_created = user is None
        if user is not None:
            if user.role is None or user.role.code != RoleCode.CONTRACTOR:
                raise ContractorPinflStaffException()
            user_id = user.id
            if user.status != UserStatus.ACTIVE:
                user.status = UserStatus.ACTIVE
        else:
            users = UserService(self.db)
            added = await self.db.user.add(
                UserAddDTO(
                    username=f"ijrochi.{data.pinfl}",
                    role_id=role.id,
                    full_name=data.full_name,
                    phone=data.phone,
                    pinfl=data.pinfl,
                    gender=data.gender,
                )
            )
            user_id = added.id
            await users._set_permissions(user_id, actor, role, None)

        # 2. Договор.
        contract = ContractORM(
            number=data.number,
            signed_on=data.signed_on,
            contractor_id=user_id,
            contractor_name=display_name(data.full_name),
            position=data.position,
            subject=data.subject,
            start_date=data.start_date,
            end_date=data.end_date,
            amount=data.amount,
            approver_id=approver.id,
            approver_name=display_name(approver.full_name),
            approver_title=data.approver_title,
            tasks=[task.model_dump() for task in data.tasks],
            created_by_id=actor.id,
        )
        self.db.session.add(contract)
        await self.db.flush()

        # 3. Карточка в кадрах (ФХШ) с паспортом, привязанная к учётке и договору.
        employee = await self.db.hr_employee.get_by_pinfl(data.pinfl)
        if employee is None:
            employee = await self.db.hr_employee.get_by_user(user_id)
        employee_created = employee is None
        if employee is None:
            employee = HrEmployeeORM(
                kind=EmployeeKind.FHSH,
                status=EmployeeStatus.ACTIVE,
                created_by_id=actor.id,
            )
            self.db.session.add(employee)
        employee.full_name = data.full_name
        employee.pinfl = data.pinfl
        employee.phone = data.phone
        employee.address = data.address
        employee.gender = data.gender or employee.gender
        employee.user_id = user_id
        employee.contract_id = contract.id
        employee.hire_date = employee.hire_date or data.start_date
        employee.duties = [task.work for task in data.tasks]
        employee.updated_by_id = actor.id
        await self.db.flush()

        # Связь employee.passport не присваиваем: у новой карточки это вызвало бы ленивую загрузку.
        passport = None if employee_created else employee.passport
        if passport is None:
            passport = HrEmployeePassportORM(employee_id=employee.id)
            self.db.session.add(passport)
        passport.series_number_enc = crypto.encrypt(data.passport)
        passport.issued_by_enc = crypto.encrypt(data.passport_issued_by)
        passport.issued_on_enc = crypto.encrypt(data.passport_issued_on.isoformat())

        action = (
            HrAuditAction.EMPLOYEE_CREATE if employee_created else HrAuditAction.EMPLOYEE_UPDATE
        )
        for audit in (action, HrAuditAction.PII_UPDATE):
            self.db.session.add(
                HrAuditLogORM(
                    user_id=actor.id,
                    action=audit,
                    entity="employee",
                    entity_id=employee.id,
                    details=f"contract {data.number}",
                    ip=ip,
                )
            )
        contract_id, employee_id = contract.id, employee.id
        await self.db.commit()

        return ContractOnboardResultDTO(
            contract=await contracts.get_detail(contract_id),
            user_id=user_id,
            user_created=user_created,
            employee_id=employee_id,
            employee_created=employee_created,
        )

    # ---------- .docx договора ----------

    async def docx(
        self, contract_id: int, actor: CurrentUserDTO, ip: str | None = None
    ) -> tuple[bytes, str]:
        contract = await ContractService(self.db).get_orm_or_404(contract_id)
        employee = await self.db.session.scalar(
            select(HrEmployeeORM).where(HrEmployeeORM.contract_id == contract.id)
        )
        if employee is None and contract.contractor_id is not None:
            employee = await self.db.hr_employee.get_by_user(contract.contractor_id)

        passport = employee.passport if employee else None
        issued_on = crypto.decrypt(passport.issued_on_enc) if passport else None
        full_name = (employee.full_name if employee else None) or (
            contract.contractor.full_name if contract.contractor else contract.contractor_name
        )
        data = ContractDocData(
            number=contract.number,
            signed_on=contract.signed_on,
            full_name=full_name or contract.contractor_name,
            passport=crypto.decrypt(passport.series_number_enc) if passport else None,
            passport_issued_by=crypto.decrypt(passport.issued_by_enc) if passport else None,
            passport_issued_on=_iso_date(issued_on),
            pinfl=(employee.pinfl if employee else None)
            or (contract.contractor.pinfl if contract.contractor else None),
            address=employee.address if employee else None,
            phone=(employee.phone if employee else None)
            or (contract.contractor.phone if contract.contractor else None),
            subject=contract.subject,
            start_date=contract.start_date,
            end_date=contract.end_date,
            amount=contract.amount,
            tasks=[ContractTask(**task) for task in contract.tasks or []],
        )
        if employee is not None:
            self.db.session.add(
                HrAuditLogORM(
                    user_id=actor.id,
                    action=HrAuditAction.PII_VIEW,
                    entity="employee",
                    entity_id=employee.id,
                    details=f"contract {contract.number} .docx",
                    ip=ip,
                )
            )
            await self.db.commit()
        content = await asyncio.to_thread(render_contract_docx, data)
        safe_number = "".join(c if c.isalnum() or c in "-_" else "_" for c in contract.number)
        return content, f"shartnoma-{safe_number}.docx"


def _iso_date(value: str | None) -> date | None:
    try:
        return date.fromisoformat(value) if value else None
    except ValueError:
        return None
