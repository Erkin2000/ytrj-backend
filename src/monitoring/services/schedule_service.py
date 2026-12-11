"""График погашения «Кўмак»: прогноз по месяцам, ближайшие платежи, просрочка, ошибки графика.

Данные — лист grafik из того же снимка таблицы, что и остальной мониторинг (тот же кэш).
Сроки считаются от даты отчёта таблицы (Hisobot sanasi = сегодня в Ташкенте).
Сверено с листом HISOBOT: «Jami kerak edi» = due_to_date, «Kechikkan asosiy» = unpaid_to_date.
"""

from collections import defaultdict
from collections.abc import Iterable
from datetime import date, datetime, timedelta
from math import ceil
from zoneinfo import ZoneInfo

from src.common.responses.exceptions import MonitoringClientNotFoundException
from src.monitoring.komak import KomakClient, KomakInstallment, KomakSnapshot, _norm
from src.monitoring.schemas.monitoring_schema import KomakFilterDTO
from src.monitoring.schemas.schedule_schema import (
    InstallmentDTO,
    InstallmentFilterDTO,
    InstallmentSort,
    InstallmentStatus,
    ScheduleIssueDTO,
    ScheduleItemDTO,
    ScheduleMonthDTO,
    SchedulePortfolioDTO,
    ScheduleSummaryDTO,
    ScheduleTotalsDTO,
    ScheduleWindowDTO,
)
from src.monitoring.services.monitoring_service import (
    KomakMonitoringService,
    KomakSource,
    komak_source,
)

TASHKENT = ZoneInfo("Asia/Tashkent")
TOLERANCE = 1.0  # сум: копейки округления графика (4 333 333,33) не делают месяц «не закрытым»
CONTRACT_MONTHS = 36


def _money(value: float) -> float:
    return round(value, 2)


def _remaining(i: KomakInstallment) -> float:
    left = i.amount - i.paid
    return left if left > TOLERANCE else 0.0


def status_of(i: KomakInstallment, today: date) -> InstallmentStatus:
    if _remaining(i) == 0:
        return InstallmentStatus.PAID
    if i.due_date < today:
        return InstallmentStatus.OVERDUE
    if i.due_date == today:
        return InstallmentStatus.DUE_TODAY
    return InstallmentStatus.PARTIAL if i.paid > TOLERANCE else InstallmentStatus.UPCOMING


def _days_late(i: KomakInstallment, status: InstallmentStatus, today: date) -> int:
    if status == InstallmentStatus.OVERDUE:
        return (today - i.due_date).days
    return i.days_late if status == InstallmentStatus.PAID else 0


def _installment(i: KomakInstallment, today: date) -> dict:
    status = status_of(i, today)
    return {
        "month_no": i.month_no,
        "due_date": i.due_date,
        "amount": _money(i.amount),
        "paid": _money(min(i.paid, i.amount) if status == InstallmentStatus.PAID else i.paid),
        "remaining": _money(_remaining(i)),
        "paid_on": i.paid_on,
        "days_late": _days_late(i, status, today),
        "penalty": _money(i.penalty),
        "penalty_paid": _money(i.penalty_paid),
        "principal_balance": _money(i.principal_balance),
        "status": status,
    }


def _today(snapshot: KomakSnapshot) -> date:
    return snapshot.report_date or datetime.now(TASHKENT).date()


def _clients_by_pinfl(snapshot: KomakSnapshot) -> dict[str, KomakClient]:
    by_pinfl: dict[str, KomakClient] = {}
    for c in snapshot.clients:
        if c.pinfl:
            by_pinfl.setdefault(c.pinfl, c)
    return by_pinfl


def _in_area(
    installments: Iterable[KomakInstallment],
    clients: dict[str, KomakClient],
    filters: KomakFilterDTO,
) -> list[KomakInstallment]:
    if not (filters.region or filters.district):
        return list(installments)
    result = []
    for i in installments:
        c = clients.get(i.pinfl)
        if (
            c
            and (not filters.region or c.region == filters.region)
            and (not filters.district or c.district == filters.district)
        ):
            result.append(i)
    return result


def _totals(items: list[KomakInstallment]) -> dict:
    return {
        "count": len(items),
        "clients": len({i.pinfl for i in items}),
        "amount": _money(sum(i.amount for i in items)),
        "paid": _money(sum(min(i.paid, i.amount) for i in items)),
        "remaining": _money(sum(_remaining(i) for i in items)),
    }


def _month_bounds(day: date) -> tuple[date, date]:
    first = day.replace(day=1)
    following = (first + timedelta(days=32)).replace(day=1)
    return first, following - timedelta(days=1)


def _issues(
    snapshot: KomakSnapshot, clients: dict[str, KomakClient], filters: KomakFilterDTO
) -> list[ScheduleIssueDTO]:
    def in_area(pinfl: str) -> bool:
        if not (filters.region or filters.district):
            return True
        c = clients.get(pinfl)
        return bool(
            c
            and (not filters.region or c.region == filters.region)
            and (not filters.district or c.district == filters.district)
        )

    def issue(kind: str, pinfl: str, name: str, detail: str) -> ScheduleIssueDTO:
        c = clients.get(pinfl)
        return ScheduleIssueDTO(
            kind=kind,
            pinfl=pinfl,
            name=c.name if c else name,
            client_number=c.number if c else None,
            detail=detail,
        )

    issues: list[ScheduleIssueDTO] = []
    no_date: dict[str, list[int]] = defaultdict(list)
    names: dict[str, str] = {}
    for pinfl, name, month_no in snapshot.schedule.rows_without_date:
        no_date[pinfl].append(month_no)
        names[pinfl] = name
    for pinfl, months in no_date.items():
        if in_area(pinfl):
            issues.append(issue("no_date", pinfl, names[pinfl], f"{len(months)}"))

    per_client: dict[str, list[KomakInstallment]] = defaultdict(list)
    for i in snapshot.schedule.installments:
        per_client[i.pinfl].append(i)
    for pinfl, items in per_client.items():
        if not in_area(pinfl):
            continue
        items.sort(key=lambda i: i.due_date)
        loan = items[0].loan_amount
        scheduled = sum(i.amount for i in items) + 0.0
        if loan and abs(scheduled - loan) > len(items) * TOLERANCE:
            issues.append(
                issue("amount_mismatch", pinfl, items[0].name, f"{scheduled:.0f}/{loan:.0f}")
            )
        gaps = [(b.due_date - a.due_date).days for a, b in zip(items, items[1:], strict=False)]
        span = (items[-1].due_date.year - items[0].due_date.year) * 12 + (
            items[-1].due_date.month - items[0].due_date.month
        )
        client = clients.get(pinfl)
        start = (client.allocated_date or client.contract_date) if client else None
        late_start = start is not None and (items[0].due_date - start).days > 31 * 9
        if (gaps and max(gaps) > 62) or span >= CONTRACT_MONTHS or late_start:
            issues.append(
                issue(
                    "long_schedule",
                    pinfl,
                    items[0].name,
                    f"{items[0].due_date.isoformat()}/{items[-1].due_date.isoformat()}",
                )
            )
        if pinfl not in clients:
            issues.append(issue("not_in_clients", pinfl, items[0].name, ""))

    scheduled = set(per_client) | set(no_date)
    for c in snapshot.clients:
        financed = "moliyalashtirildi" in _norm(c.financing_status)
        if financed and c.pinfl and c.pinfl not in scheduled and in_area(c.pinfl):
            issues.append(issue("no_schedule", c.pinfl, c.name, c.financing_status))
    return issues


class KomakScheduleService:
    def __init__(self, source: KomakSource = komak_source):
        self.source = source

    async def summary(self, filters: KomakFilterDTO) -> ScheduleSummaryDTO:
        snapshot, stale = await self.source.get()
        today = _today(snapshot)
        clients = _clients_by_pinfl(snapshot)
        items = _in_area(snapshot.schedule.installments, clients, filters)

        due = [i for i in items if i.due_date <= today]
        ahead = [i for i in items if i.due_date > today]
        overdue = [i for i in items if status_of(i, today) == InstallmentStatus.OVERDUE]
        portfolio = SchedulePortfolioDTO(
            clients_count=len({i.pinfl for i in items}),
            scheduled_total=_money(sum(i.amount for i in items)),
            due_to_date=_money(sum(i.amount for i in due)),
            paid_to_date=_money(sum(min(i.paid, i.amount) for i in due)),
            unpaid_to_date=_money(sum(_remaining(i) for i in due)),
            overdue_installments=len(overdue),
            overdue_clients=len({i.pinfl for i in overdue}),
            paid_ahead=_money(sum(min(i.paid, i.amount) for i in ahead)),
            remaining_total=_money(sum(_remaining(i) for i in items)),
            last_due_date=max((i.due_date for i in items), default=None),
        )

        month_first, month_last = _month_bounds(today)
        windows = []
        for key, start, end in (
            ("today", today, today),
            ("next_7", today, today + timedelta(days=6)),
            ("next_30", today, today + timedelta(days=29)),
            ("this_month", month_first, month_last),
        ):
            window = [i for i in items if start <= i.due_date <= end]
            windows.append(
                ScheduleWindowDTO(key=key, date_from=start, date_to=end, **_totals(window))
            )

        by_month: dict[str, list[KomakInstallment]] = defaultdict(list)
        for i in items:
            by_month[i.due_date.strftime("%Y-%m")].append(i)
        months = [
            ScheduleMonthDTO(
                month=m,
                count=len(v),
                amount=_money(sum(i.amount for i in v)),
                paid=_money(sum(min(i.paid, i.amount) for i in v)),
                remaining=_money(sum(_remaining(i) for i in v)),
                overdue=_money(sum(_remaining(i) for i in v if i.due_date < today)),
                penalty=_money(sum(i.penalty for i in v)),
                penalty_paid=_money(sum(i.penalty_paid for i in v)),
            )
            for m, v in sorted(by_month.items())
        ]

        return ScheduleSummaryDTO(
            source=KomakMonitoringService(self.source)._source_dto(
                snapshot, stale or snapshot.schedule.stale
            ),
            available=snapshot.schedule.error is None,
            error=snapshot.schedule.error,
            today=today,
            portfolio=portfolio,
            windows=windows,
            months=months,
            issues=_issues(snapshot, clients, filters),
            region_options=sorted({c.region for c in snapshot.clients if c.region}),
        )

    async def installments(
        self, filters: InstallmentFilterDTO, page: int, per_page: int | None
    ) -> dict:
        snapshot, stale = await self.source.get()
        today = _today(snapshot)
        clients = _clients_by_pinfl(snapshot)
        items = _in_area(snapshot.schedule.installments, clients, filters)
        if filters.within_days:
            last = today + timedelta(days=filters.within_days - 1)
            items = [i for i in items if today <= i.due_date <= last]
        if filters.date_from:
            items = [i for i in items if i.due_date >= filters.date_from]
        if filters.date_to:
            items = [i for i in items if i.due_date <= filters.date_to]
        if filters.status:
            items = [i for i in items if status_of(i, today) == filters.status]
        if filters.unpaid_only:
            items = [i for i in items if _remaining(i) > 0]
        if filters.search and (needle := filters.search.strip().lower()):
            digits = "".join(ch for ch in needle if ch.isdigit())

            def match(i: KomakInstallment) -> bool:
                c = clients.get(i.pinfl)
                texts = [i.name.lower()] + ([c.name.lower(), c.company.lower()] if c else [])
                if any(needle in t for t in texts):
                    return True
                phone = "".join(filter(str.isdigit, c.phone)) if c else ""
                return bool(digits) and (digits in i.pinfl or digits in phone)

            items = [i for i in items if match(i)]

        def name_of(i: KomakInstallment) -> str:
            c = clients.get(i.pinfl)
            return (c.name if c else i.name).lower()

        sorts = {
            InstallmentSort.DUE_ASC: (lambda i: (i.due_date, name_of(i)), False),
            InstallmentSort.DUE_DESC: (lambda i: (i.due_date, name_of(i)), True),
            InstallmentSort.DAYS_LATE_DESC: (
                lambda i: (_days_late(i, status_of(i, today), today), _remaining(i)),
                True,
            ),
            InstallmentSort.REMAINING_DESC: (lambda i: (_remaining(i), i.amount), True),
            InstallmentSort.NAME: (lambda i: (name_of(i), i.due_date), False),
        }
        key, reverse = sorts[filters.sort]
        items = sorted(items, key=key, reverse=reverse)

        total = len(items)
        per_page = per_page or 20
        start = (page - 1) * per_page
        page_items = []
        for i in items[start : start + per_page]:
            c = clients.get(i.pinfl)
            page_items.append(
                ScheduleItemDTO(
                    **_installment(i, today),
                    client_number=c.number if c else None,
                    name=c.name if c else i.name,
                    company=c.company if c else "",
                    pinfl=i.pinfl,
                    phone=c.phone if c else "",
                    region=c.region if c else "",
                    district=c.district if c else "",
                )
            )
        return {
            "source": KomakMonitoringService(self.source)._source_dto(
                snapshot, stale or snapshot.schedule.stale
            ),
            "today": today,
            "totals": ScheduleTotalsDTO(**_totals(items)),
            "items": page_items,
            "pagination": {
                "page": page,
                "per_page": per_page,
                "total": total,
                "pages": ceil(total / per_page) if total else 1,
            },
        }

    async def client(self, number: str) -> dict:
        """Все месяцы графика заёмщика — для карточки."""
        snapshot, _ = await self.source.get()
        client = next((c for c in snapshot.clients if c.number == number), None)
        if client is None:
            raise MonitoringClientNotFoundException()
        today = _today(snapshot)
        items = sorted(
            (i for i in snapshot.schedule.installments if client.pinfl and i.pinfl == client.pinfl),
            key=lambda i: i.due_date,
        )
        return {
            "available": snapshot.schedule.error is None,
            "today": today,
            "totals": ScheduleTotalsDTO(**_totals(items)),
            "items": [InstallmentDTO(**_installment(i, today)) for i in items],
        }
