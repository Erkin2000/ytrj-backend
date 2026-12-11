"""Мониторинг «Кўмак»: данные из Google Sheets, кэш в памяти, итоги и список заёмщиков.

Таблица читается целиком (листы Mijozlar и Tulovlar, ~1–2 с) не чаще раза в
MONITORING_CACHE_SECONDS; запросы между чтениями идут из памяти. Если Google не ответил,
отдаются прошлые данные с `stale=true`; если данных ещё не было — 503.
"""

import asyncio
import logging
import time
from collections import defaultdict
from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from math import ceil

from src.common.responses.exceptions import (
    MonitoringClientNotFoundException,
    MonitoringSourceUnavailableException,
)
from src.config import settings
from src.monitoring.komak import (
    GRAFIK_RANGE,
    MIJOZLAR_RANGE,
    TULOVLAR_RANGE,
    KomakClient,
    KomakFormatError,
    KomakSchedule,
    KomakSnapshot,
    MonitoringStatus,
    RiskFlag,
    parse_snapshot,
)
from src.monitoring.schemas.monitoring_schema import (
    AreaDTO,
    ClientSort,
    KomakClientDetailDTO,
    KomakClientDTO,
    KomakClientFilterDTO,
    KomakFilterDTO,
    KomakPaymentDTO,
    KomakSummaryDTO,
    MonthDTO,
    OverdueBucketDTO,
    PortfolioDTO,
    RiskDTO,
    SourceDTO,
    StatusCountDTO,
)
from src.monitoring.sheets import GoogleSheetsClient, SheetsError

logger = logging.getLogger(__name__)

SHEET_URL = "https://docs.google.com/spreadsheets/d/{id}/edit"
GRAFIK_TIMEOUT_SECONDS = 90.0  # обычно ~3 с, но Google иногда отвечает дольше 30 с
OVERDUE_BUCKETS: list[tuple[str, int, int | None]] = [
    ("1_30", 1, 30),
    ("31_60", 31, 60),
    ("61_90", 61, 90),
    ("90_plus", 91, None),
]


class KomakSource:
    """Кэш снимка таблицы (один на процесс)."""

    def __init__(self) -> None:
        self._snapshot: KomakSnapshot | None = None
        self._loaded_at = 0.0
        self._stale = False
        self._lock = asyncio.Lock()
        self._client = GoogleSheetsClient(
            settings.google_sa_key_path, timeout=settings.GOOGLE_SHEETS_TIMEOUT_SECONDS
        )

    def _fresh(self) -> bool:
        return (
            self._snapshot is not None
            and time.monotonic() - self._loaded_at < settings.MONITORING_CACHE_SECONDS
        )

    async def _load(self) -> KomakSnapshot:
        mijozlar, tulovlar = await self._client.batch_get(
            settings.KOMAK_SHEET_ID, [MIJOZLAR_RANGE, TULOVLAR_RANGE]
        )
        # График — отдельным запросом (лист большой, ~18 тыс. строк): если он не ответит или
        # его переименуют, итоги и заёмщики всё равно работают. Не ответил — остаётся
        # прошлый прочитанный график с stale=true; прошлого нет — error.
        grafik: list | None = None
        error = None
        try:
            (grafik,) = await self._client.batch_get(
                settings.KOMAK_SHEET_ID, [GRAFIK_RANGE], timeout=GRAFIK_TIMEOUT_SECONDS
            )
        except SheetsError as exc:
            logger.warning("Komak schedule sheet read failed: %s", exc)
            error = str(exc)
        snapshot = parse_snapshot(mijozlar, tulovlar, fetched_at=datetime.now(UTC), grafik=grafik)
        previous = self._snapshot.schedule if self._snapshot else None
        if error:
            if previous and previous.error is None:
                snapshot.schedule = KomakSchedule(
                    previous.installments, previous.rows_without_date, stale=True
                )
            else:
                snapshot.schedule.error = error
        return snapshot

    async def get(self, *, force: bool = False) -> tuple[KomakSnapshot, bool]:
        """(снимок, stale). force — перечитать таблицу сейчас; при ошибке — 503."""
        if not force and self._fresh():
            return self._snapshot, self._stale
        async with self._lock:
            if not force and self._fresh():  # пока ждали замок, таблицу уже прочитали
                return self._snapshot, self._stale
            try:
                self._snapshot = await self._load()
                self._stale = False
            except (SheetsError, KomakFormatError) as exc:
                logger.warning("Komak monitoring sheet read failed: %s", exc)
                if force or self._snapshot is None:
                    raise MonitoringSourceUnavailableException() from exc
                self._stale = True
            # и при ошибке: следующая попытка — через MONITORING_CACHE_SECONDS, а не на
            # каждый запрос, чтобы не ждать таймаут Google на каждой странице.
            self._loaded_at = time.monotonic()
            return self._snapshot, self._stale


komak_source = KomakSource()


def _share(part: float, total: float) -> float:
    return round(part / total, 4) if total else 0.0


def _money(value: float) -> float:
    return round(value, 2)


def _area_filter(clients: Iterable[KomakClient], filters: KomakFilterDTO) -> list[KomakClient]:
    return [
        c
        for c in clients
        if (not filters.region or c.region == filters.region)
        and (not filters.district or c.district == filters.district)
    ]


def _overdue(c: KomakClient) -> bool:
    return RiskFlag.DPD in c.flags or c.total_overdue > 0.5


def _portfolio(clients: list[KomakClient]) -> PortfolioDTO:
    def total(attr: str) -> float:
        return sum(getattr(c, attr) for c in clients)

    loan, paid = total("loan_amount"), total("paid")
    due, overdue_principal = total("due_to_date"), total("overdue_principal")
    return PortfolioDTO(
        clients_count=len(clients),
        loan_amount=_money(loan),
        paid=_money(paid),
        principal_balance=_money(total("principal_balance")),
        due_to_date=_money(due),
        overdue_principal=_money(overdue_principal),
        penalty=_money(total("penalty")),
        month_remaining=_money(total("month_remaining")),
        total_overdue=_money(total("total_overdue")),
        overdue_clients=sum(1 for c in clients if RiskFlag.DPD in c.flags),
        collection_rate=round(max(0.0, 1 - overdue_principal / due), 4) if due else 0.0,
        paid_share=_share(paid, loan),
    )


def _areas(clients: list[KomakClient], key: Callable[[KomakClient], str]) -> list[AreaDTO]:
    groups: dict[str, list[KomakClient]] = defaultdict(list)
    for c in clients:
        groups[key(c) or "—"].append(c)
    areas = [
        AreaDTO(
            name=name,
            clients_count=len(items),
            loan_amount=_money(sum(c.loan_amount for c in items)),
            paid=_money(sum(c.paid for c in items)),
            principal_balance=_money(sum(c.principal_balance for c in items)),
            total_overdue=_money(sum(c.total_overdue for c in items)),
            overdue_clients=sum(1 for c in items if RiskFlag.DPD in c.flags),
        )
        for name, items in groups.items()
    ]
    return sorted(areas, key=lambda a: (-a.total_overdue, -a.loan_amount, a.name))


def _client_dto(c: KomakClient) -> dict:
    return {
        "number": c.number,
        "name": c.name,
        "company": c.company,
        "pinfl": c.pinfl,
        "region": c.region,
        "district": c.district,
        "phone": c.phone,
        "status": c.status,
        "conclusion": c.conclusion,
        "loan_amount": _money(c.loan_amount),
        "paid": _money(c.paid),
        "principal_balance": _money(c.principal_balance),
        "total_overdue": _money(c.total_overdue),
        "penalty": _money(c.penalty),
        "days_overdue": c.days_overdue,
        "flags": [f for f in RiskFlag if f in c.flags],
    }


_SORTS: dict[ClientSort, tuple[Callable[[KomakClient], object], bool]] = {
    ClientSort.OVERDUE_DESC: (lambda c: (c.total_overdue, c.days_overdue), True),
    ClientSort.DAYS_DESC: (lambda c: (c.days_overdue, c.total_overdue), True),
    ClientSort.LOAN_DESC: (lambda c: c.loan_amount, True),
    ClientSort.BALANCE_DESC: (lambda c: c.principal_balance, True),
    ClientSort.NAME: (lambda c: c.name.lower(), False),
}


class KomakMonitoringService:
    def __init__(self, source: KomakSource = komak_source):
        self.source = source

    def _source_dto(self, snapshot: KomakSnapshot, stale: bool) -> SourceDTO:
        return SourceDTO(
            report_date=snapshot.report_date,
            fetched_at=snapshot.fetched_at,
            stale=stale,
            sheet_url=SHEET_URL.format(id=settings.KOMAK_SHEET_ID),
        )

    async def summary(self, filters: KomakFilterDTO, *, force: bool = False) -> KomakSummaryDTO:
        snapshot, stale = await self.source.get(force=force)
        clients = _area_filter(snapshot.clients, filters)
        count = len(clients)

        statuses = [
            StatusCountDTO(status=s, count=n, share=_share(n, count))
            for s in MonitoringStatus
            if (n := sum(1 for c in clients if c.status == s)) or s != MonitoringStatus.OTHER
        ]
        risks = []
        for flag in RiskFlag:
            flagged = [c for c in clients if flag in c.flags]
            risks.append(
                RiskDTO(
                    flag=flag,
                    count=len(flagged),
                    share=_share(len(flagged), count),
                    total_overdue=_money(sum(c.total_overdue for c in flagged)),
                )
            )
        buckets = []
        for name, low, high in OVERDUE_BUCKETS:
            items = [
                c
                for c in clients
                if _overdue(c)
                and c.days_overdue >= low
                and (high is None or c.days_overdue <= high)
            ]
            buckets.append(
                OverdueBucketDTO(
                    bucket=name,
                    count=len(items),
                    total_overdue=_money(sum(c.total_overdue for c in items)),
                )
            )

        pinfls = {c.pinfl for c in clients if c.pinfl}
        filtered = bool(filters.region or filters.district)
        months: dict[str, list[float]] = defaultdict(list)
        for p in snapshot.payments:
            if not filtered or p.pinfl in pinfls:
                months[p.paid_on.strftime("%Y-%m")].append(p.amount)

        return KomakSummaryDTO(
            source=self._source_dto(snapshot, stale),
            portfolio=_portfolio(clients),
            statuses=statuses,
            risks=risks,
            overdue_buckets=buckets,
            regions=_areas(_area_filter(snapshot.clients, KomakFilterDTO()), lambda c: c.region),
            districts=(
                _areas(
                    _area_filter(snapshot.clients, KomakFilterDTO(region=filters.region)),
                    lambda c: c.district,
                )
                if filters.region
                else []
            ),
            monthly_payments=[
                MonthDTO(month=m, amount=_money(sum(v)), count=len(v))
                for m, v in sorted(months.items())
            ],
            region_options=sorted({c.region for c in snapshot.clients if c.region}),
        )

    async def clients(self, filters: KomakClientFilterDTO, page: int, per_page: int | None) -> dict:
        snapshot, stale = await self.source.get()
        items = _area_filter(snapshot.clients, filters)
        if filters.status:
            items = [c for c in items if c.status == filters.status]
        if filters.risk:
            items = [c for c in items if filters.risk in c.flags]
        if filters.overdue_only:
            items = [c for c in items if _overdue(c)]
        if filters.search and (needle := filters.search.strip().lower()):
            digits = "".join(ch for ch in needle if ch.isdigit())
            items = [
                c
                for c in items
                if needle in c.name.lower()
                or needle in c.company.lower()
                or needle in c.contract_number.lower()
                or (
                    digits
                    and (digits in c.pinfl or digits in "".join(filter(str.isdigit, c.phone)))
                )
            ]
        key, reverse = _SORTS[filters.sort]
        items = sorted(items, key=key, reverse=reverse)

        total = len(items)
        per_page = per_page or 20
        start = (page - 1) * per_page
        return {
            "source": self._source_dto(snapshot, stale),
            "items": [KomakClientDTO(**_client_dto(c)) for c in items[start : start + per_page]],
            "pagination": {
                "page": page,
                "per_page": per_page,
                "total": total,
                "pages": ceil(total / per_page) if total else 1,
            },
        }

    async def client(self, number: str) -> KomakClientDetailDTO:
        snapshot, _ = await self.source.get()
        client = next((c for c in snapshot.clients if c.number == number), None)
        if client is None:
            raise MonitoringClientNotFoundException()
        payments = sorted(
            (p for p in snapshot.payments if client.pinfl and p.pinfl == client.pinfl),
            key=lambda p: p.paid_on,
            reverse=True,
        )
        return KomakClientDetailDTO(
            **_client_dto(client),
            contract_number=client.contract_number,
            contract_date=client.contract_date,
            allocated_date=client.allocated_date,
            mfy=client.mfy,
            legal_form=client.legal_form,
            financing_status=client.financing_status,
            activity_status=client.activity_status,
            due_to_date=_money(client.due_to_date),
            overdue_principal=_money(client.overdue_principal),
            month_remaining=_money(client.month_remaining),
            students=client.students,
            average_price=client.average_price,
            note=client.note,
            first_payment_date=client.first_payment_date,
            first_payment_delay=client.first_payment_delay,
            second_payment_date=client.second_payment_date,
            second_payment_delay=client.second_payment_delay,
            payments=[
                KomakPaymentDTO(paid_on=p.paid_on, amount=_money(p.amount), payer=p.payer)
                for p in payments
            ],
        )
