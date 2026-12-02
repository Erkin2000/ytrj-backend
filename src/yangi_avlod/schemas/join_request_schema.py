import datetime as dt
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from src.account.schemas.user_schema import PhoneStr
from src.application.schemas.application_schema import ActorDTO
from src.yangi_avlod.enums import JoinRequestStatus

PHONE_NOTE = "Телефон в формате +998XXXXXXXXX."
FullNameStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=150)]
AboutStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=2000)]
NoteStr = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]


class JoinRequestCreateDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: FullNameStr = Field(description="Ф.И.О.", examples=["Aliyev Vali Karimovich"])
    phone: PhoneStr = Field(description=PHONE_NOTE, examples=["+998901234567"])
    about_self: AboutStr = Field(description="О себе: 10–2000 символов.")
    about_business: AboutStr = Field(description="О бизнесе или идее: 10–2000 символов.")
    language: Annotated[str, StringConstraints(pattern=r"^(uz|ru|en)$")] | None = Field(
        default=None, description="Язык сайта: uz / ru / en."
    )
    # Ловушка для ботов: поле скрыто на сайте, человек его не заполняет.
    website: str | None = Field(
        default=None, max_length=200, description="Служебное поле, оставьте пустым."
    )


class JoinRequestUpdateDTO(BaseModel):
    """Передаются только изменяемые поля; `null` в `note` очищает заметку."""

    model_config = ConfigDict(extra="forbid")

    status: JoinRequestStatus | None = None
    note: NoteStr | None = None


class JoinRequestFilterDTO(BaseModel):
    status: JoinRequestStatus | None = Field(default=None, description="Фильтр по статусу.")
    search: str | None = Field(
        default=None, max_length=100, description="Поиск по Ф.И.О. или телефону."
    )


class JoinRequestDTO(BaseModel):
    id: int
    full_name: str
    phone: str
    about_self: str
    about_business: str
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
