"""Разбор таблицы «Komak hisobot tulovlar va monitoring» (Google Sheets).

Источник цифр:
- лист `Mijozlar` — по строке на заёмщика: сумма, оплачено, остаток, просрочка, пеня,
  дни просрочки, флаги DPD/FPD, вывод мониторинга (Xulosa). Первая строка после
  заголовка — итоговая (без имени), её пропускаем: итоги считаем сами, чтобы работали фильтры;
- лист `Tulovlar` — платежи: ПИНФЛ/СТИР, дата, получатель, сумма;
- лист `grafik` — график погашения: по строке на месяц каждого заёмщика (дата, сумма
  к оплате, сколько из платежей отнесено на этот месяц, дни просрочки, пеня).

Колонки ищутся по тексту заголовка (а не по букве), поэтому перестановка колонок в
таблице не ломает разбор. Пропала обязательная колонка — `KomakFormatError`.
"""

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from enum import StrEnum
from typing import Any

MIJOZLAR_RANGE = "'Mijozlar'!A1:BB3000"
TULOVLAR_RANGE = "'Tulovlar'!A1:D40000"
GRAFIK_RANGE = "'grafik'!A1:P40000"

_SHEETS_EPOCH = date(1899, 12, 30)
_QUOTES = re.compile(r"[`‘’ʻʼ']")
_SPACES = re.compile(r"\s+")


class KomakFormatError(Exception):
    """В таблице нет ожидаемого листа или колонки."""


class MonitoringStatus(StrEnum):
    """Вывод мониторинга (колонка Xulosa)."""

    TARGETED = "TARGETED"  # maqsadli
    PARTIALLY_TARGETED = "PARTIALLY_TARGETED"  # qisman maqsadli
    MISUSED = "MISUSED"  # maqsadsiz
    CLOSED = "CLOSED"  # yopilgan
    IN_PROGRESS = "IN_PROGRESS"  # jarayonda
    REMONITORING = "REMONITORING"  # qayta monitoring
    TO_MONITOR = "TO_MONITOR"  # monitoring qilinishi kerak
    NOT_SET = "NOT_SET"  # пусто
    OTHER = "OTHER"  # прочее (например, «Topilmadi»)


STATUS_BY_TEXT = {
    "maqsadli": MonitoringStatus.TARGETED,
    "qisman maqsadli": MonitoringStatus.PARTIALLY_TARGETED,
    "maqsadsiz": MonitoringStatus.MISUSED,
    "yopilgan": MonitoringStatus.CLOSED,
    "jarayonda": MonitoringStatus.IN_PROGRESS,
    "qayta monitoring": MonitoringStatus.REMONITORING,
    "monitoring qilinishi kerak": MonitoringStatus.TO_MONITOR,
}


class RiskFlag(StrEnum):
    DPD = "DPD"  # сейчас есть просрочка
    FPD = "FPD"  # первый платёж просрочен
    SPD = "SPD"  # второй платёж просрочен
    FPD5 = "FPD5"
    FPD15 = "FPD15"
    FPD30 = "FPD30"
    FPD30_90 = "FPD30_90"


@dataclass(slots=True)
class KomakClient:
    number: str
    name: str
    company: str
    pinfl: str
    contract_number: str
    contract_date: date | None
    allocated_date: date | None
    region: str
    district: str
    mfy: str
    phone: str
    legal_form: str
    financing_status: str
    activity_status: str
    conclusion: str
    status: MonitoringStatus
    loan_amount: float
    paid: float
    principal_balance: float
    due_to_date: float
    overdue_principal: float
    penalty: float
    month_remaining: float
    total_overdue: float
    days_overdue: int
    students: int | None
    average_price: float | None
    note: str
    first_payment_date: date | None
    first_payment_delay: int | None
    second_payment_date: date | None
    second_payment_delay: int | None
    flags: set[RiskFlag] = field(default_factory=set)


@dataclass(slots=True)
class KomakPayment:
    pinfl: str
    paid_on: date
    payer: str
    amount: float


@dataclass(slots=True)
class KomakInstallment:
    """Месяц графика: сколько нужно заплатить к дате и сколько на него уже отнесено."""

    pinfl: str
    name: str
    loan_amount: float
    month_no: int
    due_date: date
    amount: float
    principal_balance: float
    paid: float
    paid_on: date | None
    days_late: int
    penalty: float
    penalty_paid: float


@dataclass(slots=True)
class KomakSchedule:
    installments: list[KomakInstallment]
    rows_without_date: list[tuple[str, str, int]]  # (ПИНФЛ, имя, № месяца)
    error: str | None = None  # лист не прочитан — графика нет, остальной мониторинг работает
    stale: bool = False  # лист не ответил — показан прошлый прочитанный график


@dataclass(slots=True)
class KomakSnapshot:
    report_date: date | None
    fetched_at: datetime
    clients: list[KomakClient]
    payments: list[KomakPayment]
    schedule: KomakSchedule = field(default_factory=lambda: KomakSchedule([], []))


def _norm(value: Any) -> str:
    text = _QUOTES.sub("'", str(value)).lower()
    return _SPACES.sub(" ", text).strip()


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return _SPACES.sub(" ", str(value)).strip()


def _num(value: Any) -> float:
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, int | float):
        return float(value)
    try:
        return float(str(value).replace(" ", "").replace(",", "."))
    except ValueError:
        return 0.0


def _int_or_none(value: Any) -> int | None:
    if isinstance(value, int | float) and not isinstance(value, bool):
        return int(value)
    return None


def _flag(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool) and value >= 1


def parse_date(value: Any) -> date | None:
    """Серийный номер Sheets (46354) или строка «dd.mm.yyyy»; 0, «30.12.1899» и пусто — None."""
    if isinstance(value, int | float) and not isinstance(value, bool):
        return _SHEETS_EPOCH + timedelta(days=int(value)) if value > 0 else None
    text = str(value or "").strip()
    for fmt in ("%d.%m.%Y", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            parsed = datetime.strptime(text[:10], fmt).date()
        except ValueError:
            continue
        # Пустая ячейка-дата (0) приходит строкой «30.12.1899» — это «нет даты»
        return None if parsed == _SHEETS_EPOCH else parsed
    return None


def normalize_pinfl(value: Any) -> str:
    return re.sub(r"\D", "", _text(value))


def status_of(conclusion: str) -> MonitoringStatus:
    key = _norm(conclusion)
    if not key:
        return MonitoringStatus.NOT_SET
    return STATUS_BY_TEXT.get(key, MonitoringStatus.OTHER)


class _Columns:
    """Индексы колонок по нормализованному тексту заголовка."""

    def __init__(self, header: list[Any], sheet: str = "Mijozlar"):
        self.sheet = sheet
        self.index = {}
        for i, title in enumerate(header):
            self.index.setdefault(_norm(title), i)

    def find(self, title: str, *, prefix: bool = False, required: bool = True) -> int | None:
        key = _norm(title)
        if key in self.index:
            return self.index[key]
        if prefix:
            for name, i in self.index.items():
                if name.startswith(key):
                    return i
        if required:
            raise KomakFormatError(f"Column «{title}» not found in sheet {self.sheet}")
        return None


_FLAG_COLUMNS = {
    RiskFlag.DPD: "DPD belgisi",
    RiskFlag.FPD: "FPD belgisi",
    RiskFlag.SPD: "SPD belgisi",
    RiskFlag.FPD5: "FPD5 belgisi",
    RiskFlag.FPD15: "FPD15 belgisi",
    RiskFlag.FPD30: "FPD30 belgisi",
    RiskFlag.FPD30_90: "FPD 30–90 kun belgisi",
}


def parse_clients(rows: list[list[Any]]) -> tuple[list[KomakClient], date | None]:
    if not rows:
        raise KomakFormatError("Sheet Mijozlar is empty")
    cols = _Columns(rows[0])
    c = {
        "number": cols.find("№"),
        "name": cols.find("Loyiha tashabbuskori nomi"),
        "pinfl": cols.find("PINFL Yoki STIR"),
        "contract_date": cols.find("Shartnoma sanasi"),
        "contract_number": cols.find("Shartnoma raqami"),
        "allocated_date": cols.find("Mablag' ajratilgan sana"),
        "region": cols.find("Viloyat"),
        "district": cols.find("Tuman"),
        "mfy": cols.find("Faoliyat MFY", required=False),
        "loan_amount": cols.find("Qarz Miqdori"),
        "paid": cols.find("To'langan"),
        "principal_balance": cols.find("Asosiy qarz qoldig'i"),
        "due_to_date": cols.find("Hisobot sanasiga"),
        "overdue_principal": cols.find("Asosiy qarzdan qarzdorlik"),
        "penalty": cols.find("Penya"),
        "month_remaining": cols.find("Shu oy uchun to'lov qoldig'i", prefix=True),
        "total_overdue": cols.find("Jami qarzdorlik"),
        "days_overdue": cols.find("Kechikkan kunlar"),
        "phone": cols.find("Tel Raqami", required=False),
        "legal_form": cols.find("YATT / MCHJ", required=False),
        "financing_status": cols.find("Moliyalashtirish holati", required=False),
        "activity_status": cols.find("Faoliyat holati", required=False),
        "conclusion": cols.find("Xulosa"),
        "students": cols.find("O'quvchilar soni", required=False),
        "average_price": cols.find("O'rtacha narx", required=False),
        "note": cols.find("Izoh", required=False),
        "first_payment_date": cols.find("Birinchi to'lov sanasi", required=False),
        "first_payment_delay": cols.find("Birinchi to'lov kechikishi", prefix=True, required=False),
        "second_payment_date": cols.find("Ikkinchi to'lov sanasi", required=False),
        "second_payment_delay": cols.find(
            "Ikkinchi to'lov kechikishi", prefix=True, required=False
        ),
        "report_date": cols.find("Hisobot sanasi", required=False),
    }
    flag_cols = {flag: cols.find(title, required=False) for flag, title in _FLAG_COLUMNS.items()}
    # Название организации — колонка сразу после имени (заголовок у неё в таблице служебный).
    company_col = c["name"] + 1
    width = max(len(rows[0]), company_col + 1)

    clients: list[KomakClient] = []
    report_date: date | None = None
    for raw in rows[1:]:
        row = list(raw) + [""] * (width - len(raw))

        def get(key: str, row=row) -> Any:
            i = c[key]
            return row[i] if i is not None else ""

        if report_date is None and c["report_date"] is not None:
            report_date = parse_date(row[c["report_date"]])
        name = _text(get("name"))
        if not name:
            continue  # итоговая строка и пустые строки
        conclusion = _text(get("conclusion"))
        clients.append(
            KomakClient(
                number=_text(get("number")),
                name=name,
                company=_text(row[company_col]),
                pinfl=normalize_pinfl(get("pinfl")),
                contract_number=_text(get("contract_number")),
                contract_date=parse_date(get("contract_date")),
                allocated_date=parse_date(get("allocated_date")),
                region=_text(get("region")),
                district=_text(get("district")),
                mfy=_text(get("mfy")),
                phone=_text(get("phone")),
                legal_form=_text(get("legal_form")),
                financing_status=_text(get("financing_status")),
                activity_status=_text(get("activity_status")),
                conclusion=conclusion,
                status=status_of(conclusion),
                loan_amount=_num(get("loan_amount")),
                paid=_num(get("paid")),
                principal_balance=_num(get("principal_balance")),
                due_to_date=_num(get("due_to_date")),
                overdue_principal=_num(get("overdue_principal")),
                penalty=_num(get("penalty")),
                month_remaining=_num(get("month_remaining")),
                total_overdue=_num(get("total_overdue")),
                days_overdue=int(_num(get("days_overdue"))),
                students=_int_or_none(get("students")),
                average_price=(
                    float(v) if isinstance(v := get("average_price"), int | float) else None
                ),
                note=_text(get("note")),
                first_payment_date=parse_date(get("first_payment_date")),
                first_payment_delay=_int_or_none(get("first_payment_delay")),
                second_payment_date=parse_date(get("second_payment_date")),
                second_payment_delay=_int_or_none(get("second_payment_delay")),
                flags={f for f, i in flag_cols.items() if i is not None and _flag(row[i])},
            )
        )
    return clients, report_date


def parse_payments(rows: list[list[Any]]) -> list[KomakPayment]:
    """Лист Tulovlar: A — ПИНФЛ/СТИР, B — дата, C — получатель, D — сумма."""
    payments: list[KomakPayment] = []
    for raw in rows[1:]:
        row = list(raw) + [""] * (4 - len(raw))
        amount, paid_on = row[3], parse_date(row[1])
        if paid_on is None or not isinstance(amount, int | float) or isinstance(amount, bool):
            continue
        payments.append(
            KomakPayment(
                pinfl=normalize_pinfl(row[0]),
                paid_on=paid_on,
                payer=_text(row[2]),
                amount=float(amount),
            )
        )
    return payments


def parse_schedule(rows: list[list[Any]]) -> KomakSchedule:
    """Лист grafik. A — ПИНФЛ/СТИР (без заголовка), остальные колонки — по заголовку."""
    if not rows:
        raise KomakFormatError("Sheet grafik is empty")
    cols = _Columns(rows[0], "grafik")
    c = {
        "name": cols.find("Korxona nomi"),
        "loan_amount": cols.find("Resurs mablag'i miqdori"),
        "month_no": cols.find("To'lov oyining №"),
        "due_date": cols.find("Har oyda qaytarish sanasi", prefix=True),
        "principal_balance": cols.find("Asosiy qarz qoldig'i"),
        "amount": cols.find("Jami har oylik qaytariladigan", prefix=True),
        "paid_on": cols.find("To'lov sanasi", prefix=True),
        "paid": cols.find("Shu oy to'langan"),
        "days_late": cols.find("Kechikkan kun"),
        "penalty": cols.find("Peniya"),
        "penalty_paid": cols.find("Peniya to'langan"),
    }
    width = max(c.values()) + 1
    installments: list[KomakInstallment] = []
    without_date: list[tuple[str, str, int]] = []
    for raw in rows[1:]:
        row = list(raw) + [""] * (width - len(raw))
        pinfl = normalize_pinfl(row[0])
        if not pinfl:
            continue
        name, month_no = _text(row[c["name"]]), int(_num(row[c["month_no"]]))
        due = parse_date(row[c["due_date"]])
        if due is None:
            without_date.append((pinfl, name, month_no))
            continue
        installments.append(
            KomakInstallment(
                pinfl=pinfl,
                name=name,
                loan_amount=_num(row[c["loan_amount"]]),
                month_no=month_no,
                due_date=due,
                amount=_num(row[c["amount"]]),
                principal_balance=_num(row[c["principal_balance"]]),
                paid=_num(row[c["paid"]]),
                paid_on=parse_date(row[c["paid_on"]]),
                days_late=int(_num(row[c["days_late"]])),
                penalty=_num(row[c["penalty"]]),
                penalty_paid=_num(row[c["penalty_paid"]]),
            )
        )
    return KomakSchedule(installments=installments, rows_without_date=without_date)


def parse_snapshot(
    mijozlar: list[list[Any]],
    tulovlar: list[list[Any]],
    fetched_at: datetime,
    grafik: list[list[Any]] | None = None,
) -> KomakSnapshot:
    clients, report_date = parse_clients(mijozlar)
    schedule = KomakSchedule([], [], error="not loaded")
    if grafik is not None:
        try:
            schedule = parse_schedule(grafik)
        except KomakFormatError as exc:
            schedule = KomakSchedule([], [], error=str(exc))
    return KomakSnapshot(
        report_date=report_date,
        fetched_at=fetched_at,
        clients=clients,
        payments=parse_payments(tulovlar),
        schedule=schedule,
    )
