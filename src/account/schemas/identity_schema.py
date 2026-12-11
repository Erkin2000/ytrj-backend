"""Похожие учётки, отчёт о дубликатах и нестыковках, слияние двух учёток."""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from src.account.identity import MatchReason
from src.account.models.user_model import UserStatus
from src.act.enums import ContractStatus
from src.hr.enums import EmployeeKind, EmployeeStatus
from src.rbac.schemas.role_schema import RoleShortDTO


class LinkedEmployeeDTO(BaseModel):
    id: int
    full_name: str
    kind: EmployeeKind
    status: EmployeeStatus
    pinfl: str | None = None


class LinkedContractDTO(BaseModel):
    id: int
    number: str
    status: ContractStatus
    start_date: date | None = None
    end_date: date | None = None
    contractor_id: int | None = None
    contractor_name: str | None = None


class IdentityUserDTO(BaseModel):
    """Учётка с тем, что к ней привязано: карточка в кадрах и договоры исполнителя."""

    id: int
    username: str
    full_name: str | None = None
    pinfl: str | None = None
    pinfl_valid: bool = Field(description="Контрольная цифра ПИНФЛ сходится.")
    phone: str | None = None
    status: UserStatus
    role: RoleShortDTO | None = None
    has_password: bool = False
    sso_linked: bool = False
    last_login_at: datetime | None = None
    created_at: datetime | None = None
    employee: LinkedEmployeeDTO | None = None
    contracts: list[LinkedContractDTO] = []


class SimilarUserDTO(IdentityUserDTO):
    reasons: list[MatchReason]
    strong: bool = Field(description="Почти наверняка тот же человек (не просто тёзка).")


class UserLinksDTO(BaseModel):
    """Что держится за учётку: карточка в кадрах, договоры исполнителя и руководителя."""

    employee: LinkedEmployeeDTO | None = None
    contracts: list[LinkedContractDTO] = []
    approver_contracts: list[LinkedContractDTO] = []


class DuplicatePairDTO(BaseModel):
    users: list[IdentityUserDTO]
    reasons: list[MatchReason]
    strong: bool


class CardIssueDTO(BaseModel):
    """Нестыковка карточки в кадрах с учёткой или договором."""

    employee: LinkedEmployeeDTO
    user: IdentityUserDTO | None = None
    contract: LinkedContractDTO | None = None
    contractor: IdentityUserDTO | None = None


class InvalidPinflDTO(BaseModel):
    pinfl: str
    user: IdentityUserDTO | None = None
    employee: LinkedEmployeeDTO | None = None


class DuplicatesReportDTO(BaseModel):
    pairs: list[DuplicatePairDTO]
    invalid_pinfls: list[InvalidPinflDTO]
    card_contract_mismatch: list[CardIssueDTO] = Field(
        description="Договор карточки оформлен на другую учётку (или у карточки нет учётки)."
    )
    card_pinfl_mismatch: list[CardIssueDTO] = Field(
        description="ПИНФЛ в карточке не совпадает с ПИНФЛ учётки."
    )
    contractors_without_access: list[IdentityUserDTO] = Field(
        description="Исполнитель с действующим договором без права acts.read."
    )


# ---------- слияние ----------


class UserMergeRequestDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: int = Field(description="Учётка-дубликат: её данные переходят, сама она удаляется.")


class MergeTableDTO(BaseModel):
    table: str
    column: str
    rows: int = Field(description="Сколько строк перейдёт к сохраняемой учётке.")
    dropped: int = Field(
        default=0,
        description="Сколько строк дубликата удалится: у сохраняемой учётки такие уже есть.",
    )


class UserMergePreviewDTO(BaseModel):
    keep: IdentityUserDTO
    source: IdentityUserDTO
    tables: list[MergeTableDTO]
    copied_fields: list[str] = Field(
        description="Поля дубликата, которые перейдут, потому что у сохраняемой учётки они пустые."
    )
    blockers: list[str] = Field(description="Причины, по которым слить нельзя. Пусто — можно.")
    warnings: list[str] = []


class UserMergeResultDTO(BaseModel):
    keep: IdentityUserDTO
    tables: list[MergeTableDTO]
    copied_fields: list[str]
