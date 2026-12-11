"""Мониторинг проекта «Кўмак»: цифры из Google Sheets (право monitoring.read).

Источник — таблица «Komak hisobot tulovlar va monitoring» (листы Mijozlar, Tulovlar, grafik).
Право по умолчанию есть только у Super Admin; другим ролям выдаётся в матрице прав.
"""

from typing import Annotated

from fastapi import APIRouter, Depends

from src.common.dependencies import PaginationDep, require_permission
from src.common.responses.exceptions import (
    MonitoringClientNotFoundException,
    MonitoringSourceUnavailableException,
)
from src.common.responses.response import ResponseBuilder
from src.common.swagger.responses import COMMON_ERRORS, error_examples, success_example
from src.monitoring.schemas.monitoring_schema import KomakClientFilterDTO, KomakFilterDTO
from src.monitoring.schemas.schedule_schema import InstallmentFilterDTO
from src.monitoring.services.monitoring_service import KomakMonitoringService
from src.monitoring.services.schedule_service import KomakScheduleService
from src.rbac.permissions import Action, Module

router = APIRouter(
    prefix="/monitoring/komak",
    tags=["Мониторинг «Кўмак»"],
    dependencies=[Depends(require_permission(Module.MONITORING, Action.READ))],
)
FilterDep = Annotated[KomakFilterDTO, Depends()]
ClientFilterDep = Annotated[KomakClientFilterDTO, Depends()]
InstallmentFilterDep = Annotated[InstallmentFilterDTO, Depends()]

SOURCE = {
    "report_date": "2026-11-28",
    "fetched_at": "2026-11-28T09:30:00Z",
    "stale": False,
    "sheet_url": "https://docs.google.com/spreadsheets/d/<id>/edit",
}
CLIENT = {
    "number": "100001",
    "name": "Yusupov No'monjon Mannobjon o'g'li",
    "company": '"PAXTAOBOD GLOBUS EDU" NTM',
    "pinfl": "307980897",
    "region": "Andijon viloyati",
    "district": "Paxtobod tumani",
    "phone": "+998941055885",
    "status": "TARGETED",
    "conclusion": "maqsadli",
    "loan_amount": 130000000,
    "paid": 7500000,
    "principal_balance": 122500000,
    "total_overdue": 16571250.65,
    "penalty": 2170584.0,
    "days_overdue": 101,
    "flags": ["DPD", "FPD", "SPD", "FPD5", "FPD15"],
}
SOURCE_ERRORS = {**COMMON_ERRORS, 503: error_examples(MonitoringSourceUnavailableException)}


@router.get(
    "/summary",
    summary="Итоги «Кўмак»: портфель, оплаты, просрочка, статусы мониторинга, риски, регионы",
    description=(
        "Цифры из Google Sheets; таблица перечитывается не чаще раза в "
        "MONITORING_CACHE_SECONDS. Фильтр по вилояту добавляет разрез по туманам. "
        "`source.stale=true` — Google не ответил, показаны прошлые данные."
    ),
    responses={
        200: success_example(
            {
                "source": SOURCE,
                "portfolio": {
                    "clients_count": 641,
                    "loan_amount": 81703760000,
                    "paid": 10556604844.9,
                    "principal_balance": 71089179065.1,
                    "due_to_date": 5744119996.44,
                    "overdue_principal": 1803261829.22,
                    "penalty": 216308885.84,
                    "month_remaining": 999641513.84,
                    "total_overdue": 2019570715.06,
                    "overdue_clients": 293,
                    "collection_rate": 0.6861,
                    "paid_share": 0.1292,
                },
                "statuses": [{"status": "TARGETED", "count": 411, "share": 0.6412}],
                "risks": [{"flag": "DPD", "count": 293, "share": 0.4571, "total_overdue": 1.9e9}],
                "overdue_buckets": [{"bucket": "1_30", "count": 120, "total_overdue": 4.1e8}],
                "regions": [
                    {
                        "name": "Surxondaryo viloyati",
                        "clients_count": 102,
                        "loan_amount": 13.2e9,
                        "paid": 1.9e9,
                        "principal_balance": 11.3e9,
                        "total_overdue": 3.1e8,
                        "overdue_clients": 41,
                    }
                ],
                "districts": [],
                "monthly_payments": [{"month": "2026-10", "amount": 3.6e9, "count": 367}],
                "region_options": ["Andijon viloyati", "Buxoro viloyati"],
            },
            "Summary retrieved.",
        ),
        **SOURCE_ERRORS,
    },
)
async def get_summary(filters: FilterDep):
    data = await KomakMonitoringService().summary(filters)
    return ResponseBuilder.success(data=data, message="Summary retrieved.")


@router.post(
    "/refresh",
    summary="Перечитать таблицу Google Sheets сейчас и вернуть итоги",
    description="Не дожидаясь срока кэша. Если Google не ответил — 503, прошлые данные остаются.",
    responses={**SOURCE_ERRORS},
)
async def refresh(filters: FilterDep):
    data = await KomakMonitoringService().summary(filters, force=True)
    return ResponseBuilder.success(data=data, message="Monitoring data refreshed.")


@router.get(
    "/clients",
    summary="Заёмщики «Кўмак»: поиск, фильтры по региону, статусу, риску, просрочке",
    description="По умолчанию — по убыванию задолженности. `per_page` — до 100 (по умолчанию 20).",
    responses={
        200: success_example(
            {
                "source": SOURCE,
                "items": [CLIENT],
                "pagination": {"page": 1, "per_page": 20, "total": 293, "pages": 15},
            },
            "Clients retrieved.",
        ),
        **SOURCE_ERRORS,
    },
)
async def get_clients(filters: ClientFilterDep, pagination: PaginationDep):
    data = await KomakMonitoringService().clients(filters, pagination.page, pagination.per_page)
    return ResponseBuilder.success(data=data, message="Clients retrieved.")


@router.get(
    "/clients/{number}",
    summary="Карточка заёмщика «Кўмак»: договор, график, просрочка и платежи",
    description="`number` — номер строки «№» из таблицы (например, 100001).",
    responses={
        200: success_example(
            {
                **CLIENT,
                "contract_number": "202502644000128",
                "contract_date": "2025-12-19",
                "allocated_date": "2025-12-26",
                "mfy": "Obod MFY",
                "legal_form": "YaTT",
                "financing_status": "Loyiha moliyalashtirildi",
                "activity_status": "faol",
                "due_to_date": 21666666.65,
                "overdue_principal": 14400666.65,
                "month_remaining": 4333333.33,
                "students": 40,
                "average_price": 250000,
                "note": "",
                "first_payment_date": "2026-07-19",
                "first_payment_delay": 18,
                "second_payment_date": "2026-08-19",
                "second_payment_delay": 101,
                "payments": [
                    {"paid_on": "2026-08-06", "amount": 7500000, "payer": "YaTT Yusupov N."}
                ],
            },
            "Client retrieved.",
        ),
        **SOURCE_ERRORS,
        404: error_examples(MonitoringClientNotFoundException),
    },
)
async def get_client(number: str):
    data = await KomakMonitoringService().client(number)
    return ResponseBuilder.success(data=data, message="Client retrieved.")


INSTALLMENT = {
    "month_no": 11,
    "due_date": "2026-11-19",
    "amount": 4333333.33,
    "paid": 0,
    "remaining": 4333333.33,
    "paid_on": None,
    "days_late": 22,
    "penalty": 0,
    "penalty_paid": 0,
    "principal_balance": 108333333.33,
    "status": "OVERDUE",
}
TOTALS = {"count": 1, "clients": 1, "amount": 4333333.33, "paid": 0, "remaining": 4333333.33}


@router.get(
    "/schedule",
    summary="График погашения: прогноз по месяцам, ближайшие сроки, просрочка, ошибки графика",
    description=(
        "Лист grafik той же таблицы. Сроки — от даты отчёта таблицы. "
        "`available=false` — лист графика не прочитан, остальной мониторинг работает."
    ),
    responses={
        200: success_example(
            {
                "source": SOURCE,
                "available": True,
                "error": None,
                "today": "2026-12-11",
                "portfolio": {
                    "clients_count": 602,
                    "scheduled_total": 76874240000,
                    "due_to_date": 5951727996,
                    "paid_to_date": 4350052677,
                    "unpaid_to_date": 1601675319,
                    "overdue_installments": 400,
                    "overdue_clients": 276,
                    "paid_ahead": 7000000000,
                    "remaining_total": 64000000000,
                    "last_due_date": "2029-12-23",
                },
                "windows": [
                    {"key": "next_7", "date_from": "2026-12-11", "date_to": "2026-12-17", **TOTALS}
                ],
                "months": [
                    {
                        "month": "2026-12",
                        "count": 487,
                        "amount": 2084600000,
                        "paid": 514700000,
                        "remaining": 1569900000,
                        "overdue": 120000000,
                        "penalty": 1970000,
                        "penalty_paid": 0,
                    }
                ],
                "issues": [
                    {
                        "kind": "no_schedule",
                        "pinfl": "30101990010001",
                        "name": "Aliyev Vali",
                        "client_number": "100001",
                        "detail": "Loyiha moliyalashtirildi",
                    }
                ],
                "region_options": ["Andijon viloyati"],
            },
            "Schedule retrieved.",
        ),
        **SOURCE_ERRORS,
    },
)
async def get_schedule(filters: FilterDep):
    data = await KomakScheduleService().summary(filters)
    return ResponseBuilder.success(data=data, message="Schedule retrieved.")


@router.get(
    "/schedule/installments",
    summary="Месяцы графика: кому и сколько платить (ближайшие, просроченные, за период)",
    description=(
        "Строка — месяц графика одного заёмщика. Ближайшие: `date_from`/`date_to` + "
        "`unpaid_only=true`; просрочка: `status=OVERDUE&sort=days_late_desc`. "
        "`totals` — по всему отфильтрованному списку, не только по странице."
    ),
    responses={
        200: success_example(
            {
                "source": SOURCE,
                "today": "2026-12-11",
                "totals": TOTALS,
                "items": [
                    {
                        **INSTALLMENT,
                        "client_number": "100001",
                        "name": CLIENT["name"],
                        "company": CLIENT["company"],
                        "pinfl": CLIENT["pinfl"],
                        "phone": CLIENT["phone"],
                        "region": CLIENT["region"],
                        "district": CLIENT["district"],
                    }
                ],
                "pagination": {"page": 1, "per_page": 20, "total": 1, "pages": 1},
            },
            "Installments retrieved.",
        ),
        **SOURCE_ERRORS,
    },
)
async def get_installments(filters: InstallmentFilterDep, pagination: PaginationDep):
    data = await KomakScheduleService().installments(filters, pagination.page, pagination.per_page)
    return ResponseBuilder.success(data=data, message="Installments retrieved.")


@router.get(
    "/clients/{number}/schedule",
    summary="График погашения заёмщика: все месяцы со статусом оплаты",
    responses={
        200: success_example(
            {"available": True, "today": "2026-12-11", "totals": TOTALS, "items": [INSTALLMENT]},
            "Client schedule retrieved.",
        ),
        **SOURCE_ERRORS,
        404: error_examples(MonitoringClientNotFoundException),
    },
)
async def get_client_schedule(number: str):
    data = await KomakScheduleService().client(number)
    return ResponseBuilder.success(data=data, message="Client schedule retrieved.")
