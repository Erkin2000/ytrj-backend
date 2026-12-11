"""График погашения «Кўмак» (лист grafik): DTO."""

from datetime import date
from enum import StrEnum
from typing import Annotated

from fastapi import Query
from pydantic import BaseModel, Field

from src.monitoring.schemas.monitoring_schema import KomakFilterDTO, SourceDTO


class InstallmentStatus(StrEnum):
    PAID = "PAID"  # месяц закрыт полностью
    OVERDUE = "OVERDUE"  # срок прошёл, оплачено не всё
    DUE_TODAY = "DUE_TODAY"  # срок сегодня, оплачено не всё
    PARTIAL = "PARTIAL"  # срок впереди, часть уже оплачена заранее
    UPCOMING = "UPCOMING"  # срок впереди, ничего не оплачено


class InstallmentSort(StrEnum):
    DUE_ASC = "due_asc"
    DUE_DESC = "due_desc"
    DAYS_LATE_DESC = "days_late_desc"
    REMAINING_DESC = "remaining_desc"
    NAME = "name"


class InstallmentFilterDTO(KomakFilterDTO):
    status: Annotated[InstallmentStatus | None, Query(None, description="Статус месяца.")]
    unpaid_only: Annotated[
        bool, Query(False, description="Только не закрытые полностью (без PAID).")
    ]
    within_days: Annotated[
        int | None,
        Query(None, ge=1, le=400, description="От даты отчёта столько дней (1 — только сегодня)."),
    ]
    date_from: Annotated[date | None, Query(None, description="Дата платежа с (включительно).")]
    date_to: Annotated[date | None, Query(None, description="Дата платежа по (включительно).")]
    search: Annotated[
        str | None,
        Query(None, max_length=100, description="Ф.И.О., организация, ПИНФЛ/СТИР, телефон."),
    ]
    sort: Annotated[InstallmentSort, Query(InstallmentSort.DUE_ASC, description="Сортировка.")]


class InstallmentDTO(BaseModel):
    month_no: int = Field(description="№ месяца договора (первые 6 — льготные, в графике нет).")
    due_date: date
    amount: float = Field(description="К оплате за месяц.")
    paid: float = Field(description="Из платежей отнесено на этот месяц.")
    remaining: float = Field(description="Осталось оплатить за месяц.")
    paid_on: date | None = Field(description="Дата последнего платежа по месяцу.")
    days_late: int = Field(description="Дней просрочки: идёт сейчас или была при оплате.")
    penalty: float
    penalty_paid: float
    principal_balance: float = Field(description="Остаток основного долга на начало месяца.")
    status: InstallmentStatus


class ScheduleItemDTO(InstallmentDTO):
    client_number: str | None = Field(description="«№» в Mijozlar; null — заёмщика там нет.")
    name: str
    company: str
    pinfl: str
    phone: str
    region: str
    district: str


class ScheduleTotalsDTO(BaseModel):
    count: int = Field(description="Месяцев графика.")
    clients: int
    amount: float
    paid: float
    remaining: float


class ScheduleWindowDTO(ScheduleTotalsDTO):
    key: str = Field(description="today, next_7, next_30, this_month.")
    date_from: date
    date_to: date


class ScheduleMonthDTO(BaseModel):
    month: str = Field(description="YYYY-MM.")
    count: int
    amount: float = Field(description="К оплате по графику.")
    paid: float = Field(description="Отнесено на месяцы этого месяца (в т.ч. заранее).")
    remaining: float
    overdue: float = Field(description="Из remaining — то, чей срок уже прошёл.")
    penalty: float
    penalty_paid: float


class SchedulePortfolioDTO(BaseModel):
    clients_count: int
    scheduled_total: float = Field(description="Весь график (основной долг).")
    due_to_date: float = Field(description="Должно быть оплачено к сегодня (срок ≤ сегодня).")
    paid_to_date: float = Field(description="Из этого оплачено.")
    unpaid_to_date: float = Field(description="Срок наступил, не оплачено.")
    overdue_installments: int
    overdue_clients: int
    paid_ahead: float = Field(description="Оплачено заранее — на месяцы, срок которых впереди.")
    remaining_total: float = Field(description="Осталось получить по всему графику.")
    last_due_date: date | None


class ScheduleIssueDTO(BaseModel):
    kind: str = Field(
        description=(
            "no_date — строка графика без даты; amount_mismatch — график ≠ сумме займа; "
            "long_schedule — разрывы/даты вне срока договора; no_schedule — профинансирован, "
            "графика нет; not_in_clients — в графике есть, в Mijozlar нет."
        )
    )
    pinfl: str
    name: str
    client_number: str | None
    detail: str


class ScheduleSummaryDTO(BaseModel):
    source: SourceDTO
    available: bool = Field(description="false — лист grafik не прочитан (см. error).")
    error: str | None
    today: date = Field(description="Дата отчёта, от которой считаются сроки.")
    portfolio: SchedulePortfolioDTO
    windows: list[ScheduleWindowDTO]
    months: list[ScheduleMonthDTO]
    issues: list[ScheduleIssueDTO]
    region_options: list[str]
