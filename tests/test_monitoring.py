"""Мониторинг «Кўмак» из Google Sheets: разбор листов, кэш, итоги, список и права.

Google не вызывается: снимок таблицы собирается из строк ниже и кладётся в кэш.
"""

import time
from datetime import UTC, date, datetime

import pytest

from src.common.responses.exceptions import MonitoringSourceUnavailableException
from src.monitoring.komak import MonitoringStatus, RiskFlag, parse_date, parse_snapshot
from src.monitoring.schemas.monitoring_schema import KomakClientFilterDTO, KomakFilterDTO
from src.monitoring.services.monitoring_service import (
    KomakMonitoringService,
    KomakSource,
    komak_source,
)
from src.monitoring.sheets import SheetsError
from tests.conftest import data

HEADER = [
    "№", "Loyiha tashabbuskori nomi", 1, "PINFL Yoki STIR", "Shartnoma sanasi",
    "Shartnoma raqami", "Mablag` ajratilgan sana", "Viloyat", "Tuman ", "Faoliyat MFY ",
    "Qarz Miqdori ", "To`langan", "Asosiy qarz qoldig`i", "Hisobot sanasiga ",
    " Asosiy qarzdan qarzdorlik", "Penya", "Shu oy uchun to‘lov qoldig‘i (grafik bo‘yicha)",
    "Jami qarzdorlik", "Kechikkan kunlar", "Tel Raqami ", "YATT / MCHJ ", "Xulosa",
    "DPD belgisi", "FPD5 belgisi", "FPD30 belgisi", "Hisobot sanasi",
]  # fmt: skip
TOTALS = ["", "", "", 1, "", "", "", "", "", "", 390e6, 30e6, 360e6, 40e6, 12e6, 1e6, 0, 13e6,
          "", "", "", "", "", "", "", 46354]  # fmt: skip
MIJOZLAR = [
    HEADER,
    TOTALS,
    [100001, "TEST Aliyev Vali", '"ALFA" MCHJ', 30101990010001, "19.12.2025", "K-1", 46017,
     "Andijon viloyati", "Paxtobod tumani", "Obod MFY", 130e6, 0, 130e6, 20e6, 10e6, 1e6, 0,
     11e6, 95, "+998901112233", "MCHJ", "maqsadsiz", 1, 1, 1, 46354],
    [100002, "TEST Karimova Lola", "", 40202990020002, "20.12.2025", "K-2", 46018,
     "Andijon viloyati", "Xujabod tumani", "", 130e6, 10e6, 120e6, 10e6, 2e6, 0, 0, 2e6, 12,
     "+998902223344", "YaTT", "maqsadli", 1, 1, 0, 46354],
    [100003, "TEST Toshev Bek", "", 312345678, "21.12.2025", "K-3", 46019, "Buxoro viloyati",
     "Buxoro shahri", "", 130e6, 20e6, 110e6, 10e6, 0, 0, 0, 0, 0, "", "", "", 0, 0, 0, 46354],
    [100004, "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "",
     "", "", "", "", ""],
]  # fmt: skip
TULOVLAR = [
    ["", "Sana", "Korxona nomi", "To'langan summa"],
    [40202990020002, "05.10.2026", "YaTT Karimova", 4e6],
    [40202990020002, "06.11.2026", "YaTT Karimova", 6e6],
    [312345678, "07.11.2026", "Toshev", 20e6],
    ["", "", "", ""],
]


def snapshot():
    return parse_snapshot(MIJOZLAR, TULOVLAR, fetched_at=datetime(2026, 11, 28, tzinfo=UTC))


@pytest.fixture
def cached():
    """Кладёт тестовый снимок в общий кэш на время теста."""
    saved = (komak_source._snapshot, komak_source._loaded_at, komak_source._stale)
    komak_source._snapshot, komak_source._loaded_at, komak_source._stale = (
        snapshot(),
        time.monotonic(),
        False,
    )
    yield
    komak_source._snapshot, komak_source._loaded_at, komak_source._stale = saved


def test_parse_mijozlar_and_tulovlar():
    s = snapshot()
    assert s.report_date == date(2026, 11, 28)
    assert [c.number for c in s.clients] == ["100001", "100002", "100003"]  # без итогов и пустых
    first = s.clients[0]
    assert first.company == '"ALFA" MCHJ' and first.district == "Paxtobod tumani"
    assert first.pinfl == "30101990010001" and first.allocated_date == date(2025, 12, 26)
    assert first.status == MonitoringStatus.MISUSED
    assert first.flags == {RiskFlag.DPD, RiskFlag.FPD5, RiskFlag.FPD30}
    assert s.clients[2].status == MonitoringStatus.NOT_SET
    assert len(s.payments) == 3 and s.payments[0].paid_on == date(2026, 10, 5)
    assert parse_date(0) is None and parse_date("31.01.2026") == date(2026, 1, 31)


async def test_summary_totals_and_breakdowns(cached):
    summary = await KomakMonitoringService().summary(KomakFilterDTO())
    p = summary.portfolio
    assert p.clients_count == 3 and p.loan_amount == 390e6 and p.paid == 30e6
    assert p.total_overdue == 13e6 and p.overdue_clients == 2
    assert p.collection_rate == pytest.approx(1 - 12e6 / 40e6, abs=1e-4)
    statuses = {s.status: s.count for s in summary.statuses}
    assert statuses[MonitoringStatus.MISUSED] == 1 and statuses[MonitoringStatus.NOT_SET] == 1
    risks = {r.flag: r.count for r in summary.risks}
    assert risks[RiskFlag.DPD] == 2 and risks[RiskFlag.FPD30] == 1
    buckets = {b.bucket: b.count for b in summary.overdue_buckets}
    assert buckets == {"1_30": 1, "31_60": 0, "61_90": 0, "90_plus": 1}
    assert summary.regions[0].name == "Andijon viloyati" and summary.districts == []
    assert [(m.month, m.amount) for m in summary.monthly_payments] == [
        ("2026-10", 4e6),
        ("2026-11", 26e6),
    ]

    andijon = await KomakMonitoringService().summary(KomakFilterDTO(region="Andijon viloyati"))
    assert andijon.portfolio.clients_count == 2
    assert {d.name for d in andijon.districts} == {"Paxtobod tumani", "Xujabod tumani"}
    assert sum(m.amount for m in andijon.monthly_payments) == 10e6  # платежи только региона


async def test_client_list_filters_and_detail(cached):
    service = KomakMonitoringService()
    result = await service.clients(KomakClientFilterDTO(), page=1, per_page=None)
    assert [c.number for c in result["items"]] == ["100001", "100002", "100003"]  # долг ↓
    assert result["pagination"]["total"] == 3

    overdue = await service.clients(KomakClientFilterDTO(overdue_only=True), 1, None)
    assert [c.number for c in overdue["items"]] == ["100001", "100002"]
    fpd30 = await service.clients(KomakClientFilterDTO(risk=RiskFlag.FPD30), 1, None)
    assert [c.number for c in fpd30["items"]] == ["100001"]
    by_phone = await service.clients(KomakClientFilterDTO(search="90 222 33"), 1, None)
    assert [c.number for c in by_phone["items"]] == ["100002"]
    by_name = await service.clients(KomakClientFilterDTO(search="toshev"), 1, None)
    assert [c.number for c in by_name["items"]] == ["100003"]
    paged = await service.clients(KomakClientFilterDTO(), page=2, per_page=2)
    assert [c.number for c in paged["items"]] == ["100003"] and paged["pagination"]["pages"] == 2

    detail = await service.client("100002")
    assert detail.contract_number == "K-2" and detail.overdue_principal == 2e6
    assert [p.amount for p in detail.payments] == [6e6, 4e6]  # новые сверху


async def test_source_serves_stale_data_when_google_fails(monkeypatch):
    source = KomakSource()

    async def ok():
        return snapshot()

    async def broken():
        raise SheetsError("timeout")

    monkeypatch.setattr(source, "_load", broken)
    with pytest.raises(MonitoringSourceUnavailableException):  # данных ещё нет
        await source.get()

    monkeypatch.setattr(source, "_load", ok)
    _, stale = await source.get()
    assert stale is False

    monkeypatch.setattr(source, "_load", broken)
    source._loaded_at = 0  # срок кэша вышел
    snap, stale = await source.get()
    assert stale is True and len(snap.clients) == 3
    with pytest.raises(MonitoringSourceUnavailableException):  # ручное обновление — ошибка
        await source.get(force=True)


def test_monitoring_api_admin_only(api, role_ids, cached):
    c = api.client
    fund, _ = api.staff(role_id=role_ids["FUND_OPERATOR"])
    assert c.get("/api/v1/monitoring/komak/summary").status_code == 401
    assert c.get("/api/v1/monitoring/komak/summary", headers=fund).status_code == 403

    admin = api.superadmin
    summary = data(c.get("/api/v1/monitoring/komak/summary", headers=admin))
    assert summary["portfolio"]["clients_count"] == 3
    assert summary["source"]["report_date"] == "2026-11-28"
    clients = data(c.get("/api/v1/monitoring/komak/clients?overdue_only=true", headers=admin))
    assert [x["number"] for x in clients["items"]] == ["100001", "100002"]
    detail = data(c.get("/api/v1/monitoring/komak/clients/100002", headers=admin))
    assert len(detail["payments"]) == 2
    missing = c.get("/api/v1/monitoring/komak/clients/1", headers=admin)
    assert missing.status_code == 404
