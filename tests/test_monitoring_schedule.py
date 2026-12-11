"""График погашения «Кўмак» (лист grafik): разбор, статусы месяцев, итоги, списки и права.

Google не вызывается: снимок собирается из строк ниже и кладётся в кэш (как в test_monitoring).
Дата отчёта в Mijozlar — 46354 = 2026-11-28.
"""

import time
from datetime import UTC, date, datetime

import pytest

from src.monitoring.komak import GRAFIK_RANGE, parse_schedule, parse_snapshot
from src.monitoring.schemas.monitoring_schema import KomakFilterDTO
from src.monitoring.schemas.schedule_schema import (
    InstallmentFilterDTO,
    InstallmentSort,
    InstallmentStatus,
)
from src.monitoring.services.monitoring_service import komak_source
from src.monitoring.services.schedule_service import KomakScheduleService
from tests.conftest import data
from tests.test_monitoring import MIJOZLAR, TULOVLAR

GRAFIK_HEADER = [
    "", "Korxona nomi", " Resurs mablagʻi miqdori ", "Resurs qaytarish muddati",
    "Imtiyozli davr (asosiy qarz uchun)", "To'lov oyining №", "Har oyda qaytarish sanasi:",
    "Asosiy qarz qoldigʻi", "Har oylik qaytariladigan \nasosiy qarz miqdori",
    "Jami har oylik qaytariladigan qarz miqdori", "To'lov sanasi (oxirgi)", "Shu oy to'langan",
    "Kechikkan kun", "Peniya", "Peniya to'langan", "Qoldiq (kumulyativ)",
]  # fmt: skip
M = 4333333.33


def row(pinfl, name, month_no, due, paid=0.0, paid_on=0, late=0, penalty=0.0, amount=M):
    return [pinfl, name, 130e6, 36, 6, month_no, due, 130e6 - (month_no - 7) * M, amount,
            amount, paid_on, paid, late, penalty, penalty, 0]  # fmt: skip


ALIYEV, KARIMOVA, TOSHEV = 30101990010001, 40202990020002, 312345678
GRAFIK = [
    GRAFIK_HEADER,
    # Aliyev (Andijon, Paxtobod): октябрь и ноябрь не оплачены — просрочка
    row(ALIYEV, "Aliyev", 7, "19.10.2026", paid_on="30.12.1899"),  # так Sheets отдаёт пустую дату
    row(ALIYEV, "Aliyev", 8, "19.11.2026"),
    row(ALIYEV, "Aliyev", 9, "19.12.2026"),
    # Karimova (Andijon, Xujabod): октябрь оплачен с опозданием, ноябрь — в срок (сегодня),
    # декабрь — частично заранее
    row(KARIMOVA, "Karimova", 7, "20.10.2026", M, "25.10.2026", 5, 65000),
    row(KARIMOVA, "Karimova", 8, "28.11.2026", 1e6),
    row(KARIMOVA, "Karimova", 9, "28.12.2026", 2e6),
    # Toshev (Buxoro): всё оплачено вперёд
    row(TOSHEV, "Toshev", 7, "01.12.2026", M, "07.11.2026"),
    row(TOSHEV, "Toshev", 8, "01.01.2027", M, "07.11.2026"),
    # Строка без даты и заёмщик, которого нет в Mijozlar (с разрывом в графике)
    row(TOSHEV, "Toshev", 9, ""),
    row(55555555555555, "Nomalum", 7, "05.12.2026"),
    row(55555555555555, "Nomalum", 8, "05.06.2027"),
]


def snapshot():
    return parse_snapshot(
        MIJOZLAR, TULOVLAR, fetched_at=datetime(2026, 11, 28, tzinfo=UTC), grafik=GRAFIK
    )


@pytest.fixture
def cached():
    saved = (komak_source._snapshot, komak_source._loaded_at, komak_source._stale)
    komak_source._snapshot, komak_source._loaded_at, komak_source._stale = (
        snapshot(),
        time.monotonic(),
        False,
    )
    yield
    komak_source._snapshot, komak_source._loaded_at, komak_source._stale = saved


def test_parse_grafik():
    s = parse_schedule(GRAFIK)
    assert len(s.installments) == 10
    assert s.rows_without_date == [("312345678", "Toshev", 9)]
    first = s.installments[0]
    assert first.pinfl == "30101990010001" and first.month_no == 7
    assert first.due_date == date(2026, 10, 19) and first.amount == M
    assert first.paid_on is None
    karimova = s.installments[3]
    assert karimova.paid_on == date(2026, 10, 25) and karimova.days_late == 5

    broken = parse_snapshot(MIJOZLAR, TULOVLAR, datetime.now(UTC), grafik=[["foo"]])
    assert broken.schedule.installments == [] and "Korxona nomi" in broken.schedule.error
    assert len(broken.clients) == 3  # без графика остальной мониторинг работает


async def test_schedule_summary(cached):
    s = await KomakScheduleService().summary(KomakFilterDTO())
    assert s.available and s.today == date(2026, 11, 28)
    p = s.portfolio
    assert p.clients_count == 4
    # срок ≤ 28.11: Aliyev 7, 8; Karimova 7, 8
    assert p.due_to_date == pytest.approx(4 * M, abs=0.05)
    assert p.paid_to_date == pytest.approx(M + 1e6, abs=0.05)
    assert p.unpaid_to_date == pytest.approx(3 * M - 1e6, abs=0.05)
    assert p.overdue_installments == 2 and p.overdue_clients == 1  # Karimova 8 — срок сегодня
    assert p.paid_ahead == pytest.approx(2e6 + 2 * M, abs=0.05)
    assert p.last_due_date == date(2027, 6, 5)

    windows = {w.key: w for w in s.windows}
    assert windows["today"].count == 1 and windows["today"].remaining == pytest.approx(M - 1e6)
    assert windows["next_7"].count == 2  # 28.11 и 01.12
    assert windows["next_30"].count == 4  # 28.11, 01.12, 05.12, 19.12; 28.12 — уже 31-й день
    assert windows["this_month"].date_from == date(2026, 11, 1)

    months = {m.month: m for m in s.months}
    assert months["2026-10"].overdue == pytest.approx(M, abs=0.05)
    assert months["2026-11"].overdue == pytest.approx(M, abs=0.05)  # 28.11 — не просрочка
    assert months["2026-11"].remaining == pytest.approx(2 * M - 1e6, abs=0.05)
    assert months["2026-10"].penalty == 65000

    kinds = {(i.kind, i.pinfl) for i in s.issues}
    assert ("no_date", "312345678") in kinds
    assert ("not_in_clients", "55555555555555") in kinds
    assert ("long_schedule", "55555555555555") in kinds  # разрыв в полгода

    andijon = await KomakScheduleService().summary(KomakFilterDTO(region="Andijon viloyati"))
    assert andijon.portfolio.clients_count == 2
    # в тесте у обоих 3 месяца вместо 30 (сумма ≠ займу), и платить начали через 10 месяцев
    # после выдачи при льготе в 6 — дата графика подозрительна
    assert {(i.kind, i.client_number) for i in andijon.issues} == {
        (kind, number)
        for kind in ("amount_mismatch", "long_schedule")
        for number in ("100001", "100002")
    }


async def test_installment_lists(cached):
    service = KomakScheduleService()
    overdue = await service.installments(
        InstallmentFilterDTO(status=InstallmentStatus.OVERDUE, sort=InstallmentSort.DAYS_LATE_DESC),
        1,
        None,
    )
    assert [(i.name, i.month_no, i.days_late) for i in overdue["items"]] == [
        ("TEST Aliyev Vali", 7, 40),
        ("TEST Aliyev Vali", 8, 9),
    ]
    assert overdue["items"][0].client_number == "100001"
    assert overdue["items"][0].phone == "+998901112233"
    assert overdue["totals"].remaining == pytest.approx(2 * M, abs=0.05)

    upcoming = await service.installments(
        InstallmentFilterDTO(
            date_from=date(2026, 11, 28), date_to=date(2026, 12, 31), unpaid_only=True
        ),
        1,
        None,
    )
    assert [(i.pinfl, i.status) for i in upcoming["items"]] == [
        ("40202990020002", InstallmentStatus.DUE_TODAY),
        ("55555555555555", InstallmentStatus.UPCOMING),
        ("30101990010001", InstallmentStatus.UPCOMING),
        ("40202990020002", InstallmentStatus.PARTIAL),
    ]  # Toshev 01.12 закрыт заранее — не в списке
    assert upcoming["items"][1].client_number is None and upcoming["items"][1].name == "Nomalum"

    paid = await service.installments(InstallmentFilterDTO(status=InstallmentStatus.PAID), 1, None)
    late = next(i for i in paid["items"] if i.pinfl == "40202990020002")
    assert late.days_late == 5 and late.remaining == 0

    week = await service.installments(InstallmentFilterDTO(within_days=7), 1, None)
    assert [i.due_date for i in week["items"]] == [date(2026, 11, 28), date(2026, 12, 1)]

    by_phone = await service.installments(InstallmentFilterDTO(search="90 222 33"), 1, None)
    assert {i.pinfl for i in by_phone["items"]} == {"40202990020002"}
    paged = await service.installments(InstallmentFilterDTO(), page=2, per_page=4)
    assert len(paged["items"]) == 4 and paged["pagination"]["pages"] == 3


def test_schedule_api(api, role_ids, cached):
    c = api.client
    fund, _ = api.staff(role_id=role_ids["FUND_OPERATOR"])
    assert c.get("/api/v1/monitoring/komak/schedule").status_code == 401
    assert c.get("/api/v1/monitoring/komak/schedule", headers=fund).status_code == 403

    admin = api.superadmin
    summary = data(c.get("/api/v1/monitoring/komak/schedule", headers=admin))
    assert summary["today"] == "2026-11-28" and summary["available"] is True
    items = data(
        c.get(
            "/api/v1/monitoring/komak/schedule/installments?status=OVERDUE&per_page=1",
            headers=admin,
        )
    )
    assert items["pagination"]["total"] == 2 and items["totals"]["count"] == 2
    client = data(c.get("/api/v1/monitoring/komak/clients/100002/schedule", headers=admin))
    assert [i["status"] for i in client["items"]] == ["PAID", "DUE_TODAY", "PARTIAL"]
    assert c.get("/api/v1/monitoring/komak/clients/1/schedule", headers=admin).status_code == 404


async def test_schedule_kept_when_grafik_sheet_times_out(monkeypatch):
    from src.monitoring.services.monitoring_service import KomakSource
    from src.monitoring.sheets import SheetsError

    source = KomakSource()
    calls = {"grafik_fails": False}

    async def batch_get(sheet_id, ranges, timeout=None):
        if ranges == [GRAFIK_RANGE]:
            if calls["grafik_fails"]:
                raise SheetsError("Google Sheets is unreachable: ReadTimeout")
            return [GRAFIK]
        return [MIJOZLAR, TULOVLAR]

    monkeypatch.setattr(source._client, "batch_get", batch_get)
    snap, _ = await source.get()
    assert len(snap.schedule.installments) == 10 and not snap.schedule.stale

    calls["grafik_fails"] = True
    snap, _ = await source.get(force=True)
    assert len(snap.schedule.installments) == 10 and snap.schedule.stale  # прошлый график
    summary = await KomakScheduleService(source).summary(KomakFilterDTO())
    assert summary.available and summary.source.stale

    fresh = KomakSource()  # прошлого графика нет — ошибка, остальное работает
    monkeypatch.setattr(fresh._client, "batch_get", batch_get)
    snap, _ = await fresh.get()
    assert snap.schedule.installments == [] and "ReadTimeout" in snap.schedule.error
    assert len(snap.clients) == 3
