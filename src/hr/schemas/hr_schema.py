from datetime import date, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints

from src.account.models.user_model import Gender
from src.application.schemas.application_schema import ActorDTO
from src.hr.enums import EmployeeFileCategory, EmployeeKind, EmployeeStatus, HrAuditAction

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=255)]
Pinfl = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^\d{14}$")]
Phone = Annotated[str, StringConstraints(strip_whitespace=True, max_length=20)]
Duty = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


# ---------- справочники ----------


class DepartmentCreateDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name = Field(examples=["Moliya boʻlimi"])
    parent_id: int | None = Field(default=None, description="Вышестоящий отдел.")
    head_employee_id: int | None = Field(default=None, description="Руководитель отдела.")
    sort_order: int = Field(default=0, ge=0)


class DepartmentUpdateDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name | None = None
    parent_id: int | None = None
    head_employee_id: int | None = None
    sort_order: int | None = Field(default=None, ge=0)


class DepartmentDTO(BaseModel):
    id: int
    name: str
    parent_id: int | None
    head_employee_id: int | None
    sort_order: int
    employee_count: int = 0


class PositionCreateDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name = Field(examples=["Bosh mutaxassis"])
    department_id: int | None = None


class PositionUpdateDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name | None = None
    department_id: int | None = None


class RefDTO(BaseModel):
    id: int
    name: str


class PositionDTO(BaseModel):
    id: int
    name: str
    department: RefDTO | None = None


# ---------- объективка ----------


class EducationItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    institution: Name
    specialty: ShortText | None = None
    degree: ShortText | None = Field(default=None, examples=["Bakalavr"])
    start_year: int | None = Field(default=None, ge=1940, le=2100)
    end_year: int | None = Field(default=None, ge=1940, le=2100)


class ExperienceItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    organization: Name
    position: ShortText | None = None
    start: ShortText | None = Field(default=None, examples=["2019-09"])
    end: ShortText | None = Field(default=None, examples=["2023-06"], description="Пусто — по н.в.")
    description: Annotated[str, StringConstraints(max_length=2000)] | None = None


class LanguageItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    language: Name = Field(examples=["Ingliz tili"])
    level: ShortText | None = Field(default=None, examples=["B2"])


# ---------- сотрудник ----------


class EmployeeFields(BaseModel):
    """Общие поля создания и изменения."""

    model_config = ConfigDict(extra="forbid")

    status: EmployeeStatus | None = None
    pinfl: Pinfl | None = None
    inn: ShortText | None = None
    phone: Phone | None = None
    email: EmailStr | None = None
    birth_date: date | None = None
    gender: Gender | None = None
    address: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None
    department_id: int | None = None
    position_id: int | None = None
    hire_date: date | None = None
    dismissal_date: date | None = None
    salary: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=2)
    rate: Decimal | None = Field(default=None, gt=0, le=2, max_digits=4, decimal_places=2)
    contract_id: int | None = Field(default=None, description="Договор ГПД из модуля актов.")
    user_id: int | None = Field(
        default=None, description="Учётная запись для входа на staff.yoshlarfondi.uz."
    )
    verifix_employee_id: int | None = None
    education: list[EducationItem] | None = Field(default=None, max_length=30)
    experience: list[ExperienceItem] | None = Field(default=None, max_length=50)
    languages: list[LanguageItem] | None = Field(default=None, max_length=20)
    duties: list[Duty] | None = Field(default=None, max_length=100)
    notes: Annotated[str, StringConstraints(max_length=5000)] | None = None


class EmployeeCreateDTO(EmployeeFields):
    kind: EmployeeKind = Field(description="STAFF — штат, FHSH — специалист по договору ГПД.")
    full_name: Name = Field(examples=["Aliyev Vali Karimovich"])


class EmployeeUpdateDTO(EmployeeFields):
    kind: EmployeeKind | None = None
    full_name: Name | None = None


class EmployeeListItemDTO(BaseModel):
    id: int
    kind: EmployeeKind
    status: EmployeeStatus
    full_name: str
    department: RefDTO | None = None
    position: RefDTO | None = None
    phone: str | None = None
    email: str | None = None
    hire_date: date | None = None
    has_photo: bool = False
    user_id: int | None = None


class ContractShortDTO(BaseModel):
    id: int
    number: str
    start_date: date
    end_date: date
    status: str
    contractor_id: int | None = Field(
        default=None,
        description="Учётка исполнителя по договору: должна совпадать с `user_id` карточки.",
    )


class EmployeeDTO(EmployeeListItemDTO):
    pinfl: str | None = None
    inn: str | None = None
    birth_date: date | None = None
    gender: Gender | None = None
    address: str | None = None
    dismissal_date: date | None = None
    salary: Decimal | None = None
    rate: Decimal | None = None
    contract: ContractShortDTO | None = None
    verifix_employee_id: int | None = None
    education: list[EducationItem] = []
    experience: list[ExperienceItem] = []
    languages: list[LanguageItem] = []
    duties: list[str] = []
    notes: str | None = None
    created_by: ActorDTO | None = None
    updated_by: ActorDTO | None = None
    created_at: datetime
    updated_at: datetime


# ---------- паспорт ----------


class PassportUpdateDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    series_number: Annotated[
        str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^[A-Za-z]{2}\d{7}$")
    ] = Field(examples=["AA1234567"])
    issued_by: ShortText | None = None
    issued_on: date | None = None
    expires_on: date | None = None


class PassportDTO(BaseModel):
    series_number: str | None = None
    issued_by: str | None = None
    issued_on: date | None = None
    expires_on: date | None = None


class PassportMaskedDTO(BaseModel):
    """В портфолио — только маска; полностью — отдельным запросом (пишется в журнал)."""

    has_passport: bool
    series_number_masked: str | None = None
    expires_on: date | None = None


# ---------- файлы ----------


class EmployeeFileDTO(BaseModel):
    id: int
    category: EmployeeFileCategory
    title: str
    file_name: str
    content_type: str
    file_size: int
    sha256: str
    uploaded_by: ActorDTO | None = None
    created_at: datetime


class PortfolioDTO(BaseModel):
    employee: EmployeeDTO
    passport: PassportMaskedDTO | None = Field(
        default=None, description="null — нет права hr_pii.read."
    )
    files: list[EmployeeFileDTO] | None = Field(
        default=None, description="null — нет права hr_files.read."
    )


class AuditLogDTO(BaseModel):
    id: int
    user: ActorDTO | None = None
    action: HrAuditAction
    entity: str
    entity_id: int | None
    details: str | None
    ip: str | None
    created_at: datetime


# ---------- импорт из Excel / Word ----------


class ImportRowDTO(BaseModel):
    """Строка импорта после разбора файла: значения уже приведены к типам, ссылки — по названию."""

    model_config = ConfigDict(extra="forbid")

    row: int = Field(description="Номер строки в файле (для сообщений).")
    full_name: str | None = None
    kind: EmployeeKind | None = None
    status: EmployeeStatus | None = None
    pinfl: str | None = None
    inn: str | None = None
    phone: str | None = None
    email: str | None = None
    birth_date: date | None = None
    gender: Gender | None = None
    address: str | None = None
    department: str | None = Field(default=None, description="Название отдела.")
    position: str | None = Field(default=None, description="Название должности.")
    hire_date: date | None = None
    salary: Decimal | None = None
    rate: Decimal | None = Field(default=None, gt=0, le=2, max_digits=4, decimal_places=2)
    dismissal_date: date | None = None
    education: str | None = Field(
        default=None, max_length=255, description="Маълумоти одной строкой → запись объективки."
    )
    notes: str | None = Field(default=None, max_length=5000)
    passport_series_number: str | None = None


class ImportMatchDTO(BaseModel):
    employee_id: int
    full_name: str


class ImportPreviewRowDTO(ImportRowDTO):
    action: str = Field(
        description="create — новый сотрудник, update — найден по ПИНФЛ, skip — ошибки."
    )
    match: ImportMatchDTO | None = None
    errors: list[str] = []
    warnings: list[str] = []


class ImportPreviewDTO(BaseModel):
    source: str = Field(description="xlsx или docx.")
    sheet: str | None = Field(
        default=None, description="Лист Excel / таблица Word, откуда взяты строки."
    )
    columns: dict[str, str] = Field(description="Поле → заголовок столбца в файле.")
    ignored_columns: list[str] = Field(description="Столбцы, которые не удалось сопоставить.")
    rows: list[ImportPreviewRowDTO]
    new_departments: list[str] = Field(description="Отделы, которых ещё нет в справочнике.")
    new_positions: list[str] = Field(description="Должности, которых ещё нет в справочнике.")


class ImportCommitDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rows: list[ImportRowDTO] = Field(min_length=1, max_length=2000)
    default_kind: EmployeeKind = Field(
        default=EmployeeKind.STAFF, description="Тип для строк без столбца «тип»."
    )
    update_existing: bool = Field(
        default=True,
        description="Обновлять сотрудников, найденных по ПИНФЛ (пустые ячейки не стирают данные).",
    )
    create_missing_refs: bool = Field(
        default=True, description="Создавать отделы и должности, которых нет в справочнике."
    )


class ImportResultDTO(BaseModel):
    created: int
    updated: int
    skipped: list[dict] = Field(description="[{row, errors}] — строки, которые не загружены.")
    created_departments: list[str]
    created_positions: list[str]


class EmployeeRoleAssignDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role_id: int | None = Field(description="Роль на платформе; `null` — отозвать роль.")
    force: bool = Field(
        default=False,
        description=(
            "Сменить роль исполнителя с действующим договором (он потеряет доступ к своим "
            "актам). Без флага — 409 `hr_role_active_contract`."
        ),
    )
