from datetime import date, datetime
from enum import StrEnum
from typing import Annotated

from fastapi import Query
from pydantic import BaseModel, Field

from src.monitoring.komak import MonitoringStatus, RiskFlag


class ClientSort(StrEnum):
    OVERDUE_DESC = "overdue_desc"
    DAYS_DESC = "days_desc"
    LOAN_DESC = "loan_desc"
    BALANCE_DESC = "balance_desc"
    NAME = "name"


class KomakFilterDTO(BaseModel):
    region: Annotated[str | None, Query(None, description="Вилоят — как в таблице.")]
    district: Annotated[str | None, Query(None, description="Туман — как в таблице.")]


class KomakClientFilterDTO(KomakFilterDTO):
    status: Annotated[MonitoringStatus | None, Query(None, description="Вывод мониторинга.")]
    risk: Annotated[RiskFlag | None, Query(None, description="Только с этим флагом риска.")]
    overdue_only: Annotated[bool, Query(False, description="Только с просрочкой (> 0).")]
    search: Annotated[
        str | None,
        Query(
            None, max_length=100, description="Ф.И.О., организация, ПИНФЛ/СТИР, договор, телефон."
        ),
    ]
    sort: Annotated[ClientSort, Query(ClientSort.OVERDUE_DESC, description="Сортировка.")]


class SourceDTO(BaseModel):
    report_date: date | None = Field(description="Дата отчёта из таблицы.")
    fetched_at: datetime = Field(description="Когда данные прочитаны из Google Sheets (UTC).")
    stale: bool = Field(description="true — Google Sheets не ответил, показаны прошлые данные.")
    sheet_url: str


class PortfolioDTO(BaseModel):
    clients_count: int
    loan_amount: float = Field(description="Выдано (сумма займов).")
    paid: float = Field(description="Оплачено.")
    principal_balance: float = Field(description="Остаток основного долга.")
    due_to_date: float = Field(description="Должно быть оплачено к дате отчёта по графику.")
    overdue_principal: float = Field(description="Просрочка основного долга.")
    penalty: float = Field(description="Пеня.")
    month_remaining: float = Field(description="Остаток платежа текущего месяца по графику.")
    total_overdue: float = Field(description="Вся задолженность: просрочка + пеня.")
    overdue_clients: int = Field(description="Заёмщиков с просрочкой (DPD).")
    collection_rate: float = Field(
        description="Платёжная дисциплина: 1 − просрочка / должно быть оплачено к дате (0..1)."
    )
    paid_share: float = Field(description="Оплачено / выдано (0..1).")


class StatusCountDTO(BaseModel):
    status: MonitoringStatus
    count: int
    share: float


class RiskDTO(BaseModel):
    flag: RiskFlag
    count: int
    share: float
    total_overdue: float


class OverdueBucketDTO(BaseModel):
    bucket: str = Field(description="Дни просрочки: 1_30, 31_60, 61_90, 90_plus.")
    count: int
    total_overdue: float


class AreaDTO(BaseModel):
    name: str
    clients_count: int
    loan_amount: float
    paid: float
    principal_balance: float
    total_overdue: float
    overdue_clients: int


class MonthDTO(BaseModel):
    month: str = Field(description="Месяц YYYY-MM.")
    amount: float
    count: int


class KomakSummaryDTO(BaseModel):
    source: SourceDTO
    portfolio: PortfolioDTO
    statuses: list[StatusCountDTO]
    risks: list[RiskDTO]
    overdue_buckets: list[OverdueBucketDTO]
    regions: list[AreaDTO]
    districts: list[AreaDTO] = Field(description="Только при фильтре по вилояту.")
    monthly_payments: list[MonthDTO]
    region_options: list[str] = Field(description="Все вилояты таблицы — для фильтра.")


class KomakClientDTO(BaseModel):
    number: str
    name: str
    company: str
    pinfl: str
    region: str
    district: str
    phone: str
    status: MonitoringStatus
    conclusion: str
    loan_amount: float
    paid: float
    principal_balance: float
    total_overdue: float
    penalty: float
    days_overdue: int
    flags: list[RiskFlag]


class KomakPaymentDTO(BaseModel):
    paid_on: date
    amount: float
    payer: str


class KomakClientDetailDTO(KomakClientDTO):
    contract_number: str
    contract_date: date | None
    allocated_date: date | None
    mfy: str
    legal_form: str
    financing_status: str
    activity_status: str
    due_to_date: float
    overdue_principal: float
    month_remaining: float
    students: int | None
    average_price: float | None
    note: str
    first_payment_date: date | None
    first_payment_delay: int | None
    second_payment_date: date | None
    second_payment_delay: int | None
    payments: list[KomakPaymentDTO]
