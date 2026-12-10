"""Настройки подписи актов (dalolatnoma). Меняет только Super Admin; значения по умолчанию —
подпись от руки синими чернилами, поэтому пустая таблица ничего не ломает."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from src.act.enums import SigningMethod
from src.application.schemas.application_schema import ActorDTO

HexColor = Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")]
DEFAULT_INK = "#1d4ed8"


class ActSignaturePadSettings(BaseModel):
    """Холст для подписи от руки."""

    model_config = ConfigDict(extra="forbid")

    ink_colors: list[HexColor] = Field(
        default_factory=lambda: [DEFAULT_INK],
        min_length=1,
        max_length=8,
        description="Цвета чернил; первый — по умолчанию. Больше одного — подписант выбирает.",
    )
    pen_width: float = Field(2.5, ge=1, le=8, description="Толщина линии, px.")
    pad_height: int = Field(200, ge=120, le=400, description="Высота холста, px.")
    min_points: int = Field(
        8, ge=2, le=200, description="Сколько точек штриха нужно, чтобы кнопка стала активной."
    )
    show_animation: bool = Field(True, description="Анимация «как подписать», пока холст пуст.")
    show_baseline: bool = Field(True, description="Линия, на которой ставят подпись.")
    hint_text: str | None = Field(
        None, max_length=300, description="Своя подсказка над холстом; пусто — стандартная."
    )

    @field_validator("ink_colors")
    @classmethod
    def _unique(cls, value: list[str]) -> list[str]:
        seen: list[str] = []
        for color in value:
            if color.lower() not in seen:
                seen.append(color.lower())
        return seen

    @field_validator("hint_text")
    @classmethod
    def _blank(cls, value: str | None) -> str | None:
        return value.strip() or None if value else None


class ActSignaturePdfSettings(BaseModel):
    """Как подпись от руки выглядит в PDF."""

    model_config = ConfigDict(extra="forbid")

    width_mm: float = Field(48, ge=20, le=80, description="Наибольшая ширина рисунка, мм.")
    height_mm: float = Field(16, ge=8, le=40, description="Наибольшая высота рисунка, мм.")
    show_time: bool = Field(True, description="Время подписи под линией.")


class ActSigningSettingsDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    contractor_method: SigningMethod = Field(
        SigningMethod.HAND, description="Как подписывает исполнитель (Topshiruvchi)."
    )
    approver_method: SigningMethod = Field(
        SigningMethod.HAND, description="Как подписывает руководитель (Qabul qiluvchi)."
    )
    require_contractor_pinfl: bool = Field(
        False,
        description="Требовать ПИНФЛ исполнителя для подписи от руки (для E-IMZO нужен всегда).",
    )
    min_ink_pixels: int = Field(
        40,
        ge=10,
        le=5000,
        description="Проверка на сервере: сколько закрашенных пикселей — подпись.",
    )
    pad: ActSignaturePadSettings = Field(default_factory=ActSignaturePadSettings)
    pdf: ActSignaturePdfSettings = Field(default_factory=ActSignaturePdfSettings)


class ActSigningSettingsViewDTO(ActSigningSettingsDTO):
    updated_at: datetime | None = None
    updated_by: ActorDTO | None = None
