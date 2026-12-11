from datetime import date, datetime
from enum import StrEnum
from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from src.account.models.user_model import CouncilLoginMethod, Gender, UserStatus
from src.rbac.schemas.permission_schema import PermissionDTO
from src.rbac.schemas.role_schema import RoleShortDTO

PasswordStr = Annotated[str, StringConstraints(min_length=8, max_length=128)]
UsernameStr = Annotated[
    str,
    StringConstraints(min_length=3, max_length=100, pattern=r"^[A-Za-z0-9_.@-]+$"),
]
PhoneStr = Annotated[str, StringConstraints(pattern=r"^\+998\d{9}$")]
PinflStr = Annotated[str, StringConstraints(pattern=r"^\d{14}$")]
PassportStr = Annotated[str, StringConstraints(pattern=r"^[A-Z]{2}\d{7}$")]
InnStr = Annotated[str, StringConstraints(pattern=r"^\d{9}$")]


class BankShortDTO(BaseModel):
    id: int
    code: str
    name: str


class UserDTO(BaseModel):
    id: int
    username: str
    full_name: str | None = None
    phone: str | None = None
    email: str | None = None
    status: UserStatus
    role: RoleShortDTO | None = None
    bank: BankShortDTO | None = None
    organization: str | None = None
    region: str | None = None
    has_password: bool = False
    sso_linked: bool = False
    is_direction_admin: bool = False
    council_login_method: CouncilLoginMethod | None = Field(
        default=None,
        description="Способ входа члена Совета: `EIMZO` | `PASSWORD`; у остальных ролей — `null`.",
    )
    last_login_at: datetime | None = None
    created_at: datetime | None = None


class UserDetailDTO(UserDTO):
    passport_number: str | None = None
    pinfl: str | None = None
    inn: str | None = None
    gender: Gender | None = None
    date_of_birth: date | None = None
    updated_at: datetime | None = None
    permissions: list[str] = []


class Direction(StrEnum):
    FUND = "FUND"
    BANK = "BANK"
    COUNCIL = "COUNCIL"


class ImpersonationInfoDTO(BaseModel):
    id: int
    admin_id: int | None = None
    admin_name: str
    expires_at: datetime


class UserProfileDTO(BaseModel):
    id: int
    username: str
    full_name: str | None = None
    phone: str | None = None
    passport_number: str | None = None
    pinfl: str | None = None
    inn: str | None = None
    email: str | None = None
    gender: Gender | None = None
    date_of_birth: date | None = None
    status: UserStatus
    role: RoleShortDTO | None = None
    bank: BankShortDTO | None = None
    is_superuser: bool
    is_staff: bool = Field(
        description="Сотрудник (Super Admin, Фонд, банк, Совет, маркетинг): можно пускать в "
        "админ-панель. Заявитель и пользователь без роли — `false`."
    )
    is_direction_admin: bool = Field(
        default=False,
        description="Админ направления: управляет сотрудниками своего направления через `/users`.",
    )
    direction: Direction | None = Field(
        default=None,
        description="Направление сотрудника: `FUND` | `BANK` | `COUNCIL`; у остальных — `null`.",
    )
    permissions: list[str] = Field(
        description="Итоговые права: личные права ∩ права роли; у Super Admin — весь каталог."
    )
    profile_complete: bool = Field(
        description="Все данные заявителя заполнены — можно создавать заявку."
    )
    missing_fields: list[str] = Field(
        default_factory=list,
        description="Поля профиля, которые нужно дополнить перед подачей заявки.",
    )
    last_login_at: datetime | None = None
    impersonation: ImpersonationInfoDTO | None = Field(
        default=None,
        description="Не `null`, когда это вход Super Admin под пользователем: кто вошёл и до когда.",
    )


class UserProfileUpdateDTO(BaseModel):
    """Дополнение собственного профиля. Ф.И.О. и ПИНФЛ приходят из YIA SSO
    и здесь не принимаются (лишние поля отклоняются с 422)."""

    model_config = ConfigDict(extra="forbid")

    phone: PhoneStr | None = Field(default=None, examples=["+998901234567"])
    passport_number: PassportStr | None = Field(
        default=None,
        description="Серия и номер паспорта или ID-карты без пробелов.",
        examples=["AA1234567"],
    )
    inn: InnStr | None = Field(default=None, examples=["123456789"])
    email: EmailStr | None = Field(default=None, examples=["user@example.com"])
    gender: Gender | None = Field(default=None, examples=["MALE"])
    date_of_birth: date | None = Field(default=None, examples=["1998-05-20"])

    @field_validator("passport_number", mode="before")
    @classmethod
    def _normalize_passport(cls, value):
        if isinstance(value, str):
            return value.replace(" ", "").upper()
        return value

    @field_validator("date_of_birth")
    @classmethod
    def _date_in_past(cls, value: date | None) -> date | None:
        if value is not None and value >= date.today():
            raise ValueError("Дата рождения должна быть в прошлом")
        return value


class CurrentUserDTO(BaseModel):
    """Пользователь из access-токена: роль, права, scope."""

    id: int
    username: str
    full_name: str | None = None
    status: UserStatus
    is_superuser: bool
    permissions: set[str]
    role: RoleShortDTO | None = None
    bank_id: int | None = None
    is_direction_admin: bool = False
    # Заполнено, когда под пользователем вошёл Super Admin (claim `imp` токена).
    impersonation_id: int | None = None
    impersonator_id: int | None = None
    impersonator_name: str | None = None
    impersonation_expires_at: datetime | None = None

    @property
    def is_impersonated(self) -> bool:
        return self.impersonation_id is not None

    @property
    def is_active(self) -> bool:
        return self.status == UserStatus.ACTIVE

    @property
    def role_code(self) -> str | None:
        return self.role.code if self.role else None

    def has_permission(self, code: str) -> bool:
        return self.is_superuser or code in self.permissions


class UserRequestAddDTO(BaseModel):
    """Сотрудник входит через YIA Portal (по ПИНФЛ) и/или по логину и паролю:
    нужен хотя бы один из способов."""

    username: UsernameStr
    password: PasswordStr | None = None
    pinfl: PinflStr | None = Field(default=None, examples=["30101900000011"])
    role_id: int | None = None
    permissions: list[str] | None = Field(default=None, examples=[["applications.read"]])
    is_direction_admin: bool = False
    council_login_method: CouncilLoginMethod | None = Field(
        default=None,
        description="Только для роли «Член Совета»: `EIMZO` — вход ключом ЭЦП (нужен `pinfl`), "
        "`PASSWORD` — по логину и паролю (нужен `password`). Выбирает Super Admin; "
        "по умолчанию `EIMZO`.",
        examples=["PASSWORD"],
    )
    full_name: str | None = None
    phone: PhoneStr | None = None
    email: EmailStr | None = None
    gender: Gender | None = None
    date_of_birth: date | None = None
    bank_id: int | None = None
    organization: str | None = None
    region: str | None = None

    @model_validator(mode="after")
    def _login_method_required(self):
        if not self.password and not self.pinfl:
            raise ValueError("Укажите ПИНФЛ (вход через YIA Portal) и/или пароль")
        return self


class UserRequestUpdateDTO(BaseModel):
    username: UsernameStr | None = None
    password: PasswordStr | None = None
    pinfl: PinflStr | None = None
    permissions: list[str] | None = None
    is_direction_admin: bool | None = None
    council_login_method: CouncilLoginMethod | None = Field(
        default=None,
        description="Только для роли «Член Совета»: `EIMZO` — вход ключом ЭЦП (нужен `pinfl`), "
        "`PASSWORD` — по логину и паролю (нужен `password`). Выбирает Super Admin; "
        "по умолчанию `EIMZO`.",
        examples=["PASSWORD"],
    )
    role_id: int | None = None
    full_name: str | None = None
    phone: PhoneStr | None = None
    email: EmailStr | None = None
    gender: Gender | None = None
    date_of_birth: date | None = None
    bank_id: int | None = None
    organization: str | None = None
    region: str | None = None


class UserStatusUpdateDTO(BaseModel):
    status: UserStatus
    reason: str | None = None


class UserRoleAssignDTO(BaseModel):
    role_id: int | None = None  # None — отзыв роли
    bank_id: int | None = None


class UserAddDTO(BaseModel):
    username: str
    hashed_password: str | None = None
    role_id: int | None = None
    is_direction_admin: bool = False
    council_login_method: CouncilLoginMethod = CouncilLoginMethod.EIMZO
    full_name: str | None = None
    phone: str | None = None
    email: str | None = None
    bank_id: int | None = None
    organization: str | None = None
    region: str | None = None
    sso_sub: str | None = None
    passport_number: str | None = None
    pinfl: str | None = None
    inn: str | None = None
    gender: Gender | None = None
    date_of_birth: date | None = None


class UserUpdateDTO(BaseModel):
    username: str | None = None
    hashed_password: str | None = None
    role_id: int | None = None
    is_direction_admin: bool | None = None
    council_login_method: CouncilLoginMethod | None = None
    full_name: str | None = None
    phone: str | None = None
    email: str | None = None
    bank_id: int | None = None
    organization: str | None = None
    region: str | None = None
    status: UserStatus | None = None
    sso_sub: str | None = None
    passport_number: str | None = None
    pinfl: str | None = None
    inn: str | None = None
    gender: Gender | None = None
    date_of_birth: date | None = None
    last_login_at: datetime | None = None


class GrantablePermissionsDTO(BaseModel):
    role_id: int
    role_code: str
    permissions: list[PermissionDTO] = Field(
        description="Права по коду (`code`), с названием и описанием на ru / uz / en."
    )


class UserSessionDTO(BaseModel):
    id: int
    created_at: datetime
    expires_at: datetime
    is_revoked: bool
    user_agent: str | None = None
    ip_address: str | None = None


class UserFilterDTO(BaseModel):
    search: str | None = None
    role_id: int | None = None
    role_code: str | None = None
    status: UserStatus | None = None
    bank_id: int | None = None
