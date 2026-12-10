import datetime as dt
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from src.account.schemas.user_schema import PhoneStr
from src.application.schemas.application_schema import ActorDTO
from src.yangi_avlod.enums import BusinessForm, BusinessRole, Gender, JoinRequestStatus, Region

PHONE_NOTE = "Телефон в формате +998XXXXXXXXX."
MIN_AGE, MAX_AGE = 14, 100
FullNameStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=150)]
AboutStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=2000)]
NoteStr = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]
NameStr = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
ShortStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)]
OtherStr = Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)]

# Обязательны в новой анкете; у старой формы их нет.
FORM_REQUIRED = (
    "birth_date",
    "gender",
    "region",
    "business_role",
    "activity_field",
    "product_description",
    "business_form",
)


class JoinRequestCreateDTO(BaseModel):
    """Анкета «Bizga qo'shiling». Пока на сайте может оставаться старая форма, принимается
    и она: `about_self` + `about_business` вместо полей анкеты."""

    model_config = ConfigDict(extra="forbid")

    full_name: FullNameStr = Field(description="Имя и фамилия.", examples=["Aliyev Vali"])
    birth_date: dt.date | None = Field(
        default=None, description="Дата рождения: возраст от 14 до 100 лет."
    )
    gender: Gender | None = None
    phone: PhoneStr = Field(description=PHONE_NOTE, examples=["+998901234567"])
    region: Region | None = Field(default=None, description="Регион (14 вариантов).")
    business_name: NameStr | None = Field(
        default=None, description="Название бизнеса или бренда; можно не указывать."
    )
    business_role: BusinessRole | None = Field(default=None, description="Роль в бизнесе.")
    business_role_other: OtherStr | None = Field(
        default=None, description="Своя роль, когда `business_role` = OTHER."
    )
    activity_field: ShortStr | None = Field(
        default=None, description="Направление деятельности: 2–200 символов."
    )
    product_description: AboutStr | None = Field(
        default=None, description="Продукция или услуги подробно: 10–2000 символов."
    )
    business_form: BusinessForm | None = Field(default=None, description="Форма бизнеса.")
    business_form_other: OtherStr | None = Field(
        default=None, description="Своя форма, когда `business_form` = OTHER."
    )
    language: Annotated[str, StringConstraints(pattern=r"^(uz|ru|en)$")] | None = Field(
        default=None, description="Язык сайта: uz / ru / en."
    )
    # Ловушка для ботов: поле скрыто на сайте, человек его не заполняет.
    website: str | None = Field(
        default=None, max_length=200, description="Служебное поле, оставьте пустым."
    )
    about_self: AboutStr | None = Field(default=None, description="Старая форма: о себе.")
    about_business: AboutStr | None = Field(default=None, description="Старая форма: о бизнесе.")

    @property
    def is_legacy(self) -> bool:
        return self.about_business is not None and self.product_description is None

    @model_validator(mode="after")
    def _check(self):
        if self.is_legacy:
            if self.about_self is None:
                raise ValueError("Заполните about_self")
            return self
        missing = [name for name in FORM_REQUIRED if getattr(self, name) is None]
        if missing:
            raise ValueError(f"Заполните поля: {', '.join(missing)}")
        if self.business_role == BusinessRole.OTHER and not self.business_role_other:
            raise ValueError("Укажите свою роль в business_role_other")
        if self.business_form == BusinessForm.OTHER and not self.business_form_other:
            raise ValueError("Укажите свою форму бизнеса в business_form_other")
        today = dt.date.today()
        assert self.birth_date is not None
        age = (
            today.year
            - self.birth_date.year
            - ((today.month, today.day) < (self.birth_date.month, self.birth_date.day))
        )
        if not MIN_AGE <= age <= MAX_AGE:
            raise ValueError("Проверьте дату рождения")
        return self


class JoinRequestUpdateDTO(BaseModel):
    """Передаются только изменяемые поля; `null` в `note` очищает заметку."""

    model_config = ConfigDict(extra="forbid")

    status: JoinRequestStatus | None = None
    note: NoteStr | None = None


class JoinRequestFilterDTO(BaseModel):
    status: JoinRequestStatus | None = Field(default=None, description="Фильтр по статусу.")
    region: Region | None = Field(default=None, description="Фильтр по региону.")
    search: str | None = Field(
        default=None, max_length=100, description="Поиск по Ф.И.О. или телефону."
    )


class JoinRequestDTO(BaseModel):
    id: int
    full_name: str
    birth_date: dt.date | None = None
    gender: Gender | None = None
    phone: str
    region: Region | None = None
    business_name: str | None = None
    business_role: BusinessRole | None = None
    business_role_other: str | None = None
    activity_field: str | None = None
    product_description: str
    business_form: BusinessForm | None = None
    business_form_other: str | None = None
    about_self: str | None = None
    language: str | None = None
    status: JoinRequestStatus
    note: str | None = None
    updated_by: ActorDTO | None = None
    created_at: dt.datetime
    updated_at: dt.datetime


class JoinRequestCountsDTO(BaseModel):
    total: int
    NEW: int
    CONTACTED: int
    ACCEPTED: int
    REJECTED: int
