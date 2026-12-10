from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    field_validator,
)

from src.application.schemas.application_schema import ActorDTO
from src.bulletin.schemas.bulletin_schema import DATETIME_HINT, as_aware
from src.product.enums import LANGUAGES, Language
from src.vacancy.enums import EmploymentType, VacancyState

TitleStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=255)]
TextStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20000)]
ShortStr = Annotated[str, StringConstraints(strip_whitespace=True, max_length=255)]
PhoneStr = Annotated[str, StringConstraints(strip_whitespace=True, max_length=32)]
UrlStr = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=500, pattern=r"^https?://\S+$"),
]

TRANSLATIONS_NOTE = (
    "Переводы: `uz` обязателен, `ru` и `en` — по желанию (сайт покажет узбекский). "
    "При изменении переданный список заменяет все переводы."
)
STATUS_NOTE = (
    "`ACTIVE` — опубликовать сейчас на 5 дней; `SCHEDULED` — опубликовать в `publish_at` "
    "(обязательна, в будущем); `DRAFT` — черновик, на сайте не виден."
)

VACANCY_TRANSLATIONS_EXAMPLE = [
    {
        "language": "uz",
        "title": "Bosh mutaxassis (moliya)",
        "description": "Vazifalar:\n- moliyaviy hisobotlar\n\nTalablar:\n- oliy maʼlumot",
    },
    {
        "language": "ru",
        "title": "Главный специалист (финансы)",
        "description": "Обязанности:\n- финансовая отчётность\n\nТребования:\n- высшее образование",
    },
]


def check_vacancy_languages[T: "VacancyTranslationDTO"](items: list[T]) -> list[T]:
    seen: dict[Language, T] = {}
    for item in items:
        if item.language in seen:
            raise ValueError(f"Язык указан дважды: {item.language.value}")
        seen[item.language] = item
    if Language.UZ not in seen:
        raise ValueError("Нужен перевод на узбекский (uz)")
    return [seen[lang] for lang in LANGUAGES if lang in seen]


class VacancyTranslationDTO(BaseModel):
    language: Language = Field(examples=["uz"])
    title: TitleStr = Field(description="Название должности, до 255 символов.")
    description: TextStr = Field(
        description="Обязанности, требования, условия — обычный текст с переносами строк."
    )


VacancyTranslations = Annotated[
    list[VacancyTranslationDTO],
    Field(min_length=1, max_length=3),
    AfterValidator(check_vacancy_languages),
]

CreateStatus = Literal[VacancyState.ACTIVE, VacancyState.SCHEDULED, VacancyState.DRAFT]


class VacancyFieldsMixin(BaseModel):
    department: ShortStr | None = Field(default=None, description="Отдел / подразделение.")
    location: ShortStr | None = Field(default=None, description="Место работы.")
    employment_type: EmploymentType | None = Field(default=None, description="Тип занятости.")
    salary: ShortStr | None = Field(
        default=None, description="Зарплата свободным текстом («Kelishiladi», «8–10 mln soʻm»)."
    )
    contact_phone: PhoneStr | None = Field(default=None, description="Телефон для связи.")
    contact_email: EmailStr | None = Field(default=None, description="Email для резюме.")
    apply_url: UrlStr | None = Field(
        default=None, description="Ссылка на форму отклика (http/https)."
    )

    @field_validator("department", "location", "salary", "contact_phone", "apply_url", mode="after")
    @classmethod
    def _blank_to_none(cls, value: str | None) -> str | None:
        return value or None

    @field_validator("contact_email", mode="before")
    @classmethod
    def _blank_email(cls, value):
        return None if isinstance(value, str) and not value.strip() else value


class VacancyCreateDTO(VacancyFieldsMixin):
    model_config = ConfigDict(extra="forbid")

    translations: VacancyTranslations = Field(
        description=TRANSLATIONS_NOTE, examples=[VACANCY_TRANSLATIONS_EXAMPLE]
    )
    status: CreateStatus = Field(default=VacancyState.ACTIVE, description=STATUS_NOTE)
    publish_at: datetime | None = Field(
        default=None, description=f"Время публикации для `SCHEDULED`. {DATETIME_HINT}"
    )

    _aware = field_validator("publish_at")(as_aware)


class VacancyUpdateDTO(VacancyFieldsMixin):
    """Передаются только меняемые поля; `null` очищает необязательное поле."""

    model_config = ConfigDict(extra="forbid")

    translations: VacancyTranslations | None = Field(default=None, description=TRANSLATIONS_NOTE)
    status: VacancyState | None = Field(
        default=None,
        description=(
            "`ACTIVE` — опубликовать сейчас на 5 дней (так же снова публикуется архивная); "
            "`SCHEDULED` + `publish_at` — отложить; `DRAFT` — снять с сайта в черновик; "
            "`ARCHIVED` — сразу в архив."
        ),
    )
    publish_at: datetime | None = Field(
        default=None, description=f"Время публикации для `SCHEDULED`. {DATETIME_HINT}"
    )

    _aware = field_validator("publish_at")(as_aware)


class VacancyFilterDTO(BaseModel):
    state: VacancyState | None = Field(default=None, description="Состояние вакансии.")
    search: str | None = Field(default=None, max_length=100, description="Поиск по названию.")


class VacancyPublicFilterDTO(BaseModel):
    archived: bool = Field(default=False, description="`true` — архив (срок показа истёк).")


class VacancyTranslationOutDTO(BaseModel):
    language: Language
    title: str
    description: str


class VacancyBaseOutDTO(BaseModel):
    id: int
    translations: list[VacancyTranslationOutDTO]
    department: str | None = None
    location: str | None = None
    employment_type: EmploymentType | None = None
    salary: str | None = None
    contact_phone: str | None = None
    contact_email: str | None = None
    apply_url: str | None = None


class VacancyPublicDTO(VacancyBaseOutDTO):
    published_at: datetime
    expires_at: datetime
    archived: bool


class VacancyDTO(VacancyBaseOutDTO):
    state: VacancyState
    publish_at: datetime | None = None
    expires_at: datetime | None = None
    created_by: ActorDTO | None = None
    updated_by: ActorDTO | None = None
    created_at: datetime
    updated_at: datetime
