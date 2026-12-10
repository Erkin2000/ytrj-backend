"""Разбор выписки казначейства и отнесение операций к статьям дашборда.

Выписка: лист с шапкой («Информация о движении средств по лицевым счетам», организация,
номер счёта, период «01.01.2025 - 31.12.2025») и таблицей с колонками
ID / Тип документа / № докум. / Дата / Сумма / Плательщик / Получатель / Детали платежи /
Статьи расходов / Вид / Фин. Год. «Статьи расходов» — пары «код;сумма в тийинах;».
"""

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from io import BytesIO

from openpyxl import load_workbook

CURRENCIES = {"860": "UZS", "840": "USD"}

# ИНН банков-получателей ресурсов -> короткое имя
BANKS_BY_INN = {
    "206916313": "Biznesni rivojlantirish bank",
    "200836354": "Milliy bank",
    "200833707": "Sanoat-qurilish bank",
    "200547792": "Mikrokreditbank",
    "201055108": "Turonbank",
    "201589828": "Asakabank",
    "207243390": "Agrobank",
    "207215726": "Xalq banki",
    "207324986": "Anor bank",
    "310329897": "Apex bank",
    "200829053": "Aloqabank",
    "200242936": "Hamkorbank",
    "200938285": "Ipoteka bank",
    "201059306": "Kapitalbank",
}
# Банк по тексту назначения (валютные поступления идут через казначейство)
BANK_WORDS = [
    ("BIZNESNI", "Biznesni rivojlantirish bank"),
    ("MICROCREDIT", "Mikrokreditbank"),
    ("MIKROKREDIT", "Mikrokreditbank"),
    ("XALQ", "Xalq banki"),
    ("AGROBANK", "Agrobank"),
    ("ASAKA", "Asakabank"),
    ("TURON", "Turonbank"),
    ("SANOAT", "Sanoat-qurilish bank"),
    ("TASHQI IQTISODIY", "Milliy bank"),
    ("NATIONAL BANK", "Milliy bank"),
    ("ALOQA", "Aloqabank"),
    ("IPOTEKA", "Ipoteka bank"),
    ("HAMKOR", "Hamkorbank"),
    ("KAPITAL", "Kapitalbank"),
    ("ANOR", "Anor bank"),
]

# Статьи содержания аппарата по префиксу экономического кода
OPEX_PREFIXES = [
    ("4111", "opex_salary"),
    ("4121", "opex_social_tax"),
    ("421", "opex_travel"),
    ("4252", "opex_supplies"),
    ("4292", "opex_telecom"),
    ("4299", "opex_services"),
    ("4354", "opex_equipment"),
    ("4355", "opex_software"),
    ("4711", "opex_sick_leave"),
    ("482114", "opex_commission"),
]

REQUIRED_COLUMNS = {
    "ID": "id",
    "Тип документа": "doc_type",
    "Дата": "date",
    "Сумма": "amount",
    "Вид": "kind",
}
OPTIONAL_COLUMNS = {
    "№ докум.": "doc_no",
    "Плательщик": "payer",
    "Получатель": "recipient",
    "Детали платежи": "details",
    "Статьи расходов": "items",
}
KINDS = {"поступление": "receipt", "расход": "payment", "возврат": "return"}

ACCOUNT_RE = re.compile(r"^\d{27}$")
PERIOD_RE = re.compile(r"(\d{2}\.\d{2}\.\d{4})\s*-\s*(\d{2}\.\d{2}\.\d{4})")
DEPOSIT_OUT_RE = re.compile(r"заявке\s*№\s*(\d+)", re.IGNORECASE)
DEPOSIT_IN_RE = re.compile(r"(?:BT|ВТ)[\s-]*(\d{4,6})")
RATE_RE = re.compile(r"под\s*(\d{1,2}[.,]\d{1,2})\s*%")


class StatementError(Exception):
    """Файл не похож на выписку казначейства; `code` уходит во фронтенд."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


@dataclass
class StatementLine:
    external_id: int
    line_no: int
    op_date: date
    doc_no: str | None
    kind: str
    direction: str
    amount: Decimal
    category: str
    budget_code: str | None
    counterparty: str | None
    counterparty_inn: str | None
    bank: str | None
    contract_ref: str | None
    payer: str | None
    recipient: str | None
    details: str | None


@dataclass
class Statement:
    account_number: str
    currency: str
    period_from: date | None
    period_to: date | None
    lines: list[StatementLine] = field(default_factory=list)


def account_name_from_file(file_name: str, account_number: str, currency: str) -> str:
    """«307…225004_100_mln_so'mgacha_imtiyozli_kredit_Yoshlar.xlsm» -> «100 mln so'mgacha imtiyozli kredit»."""
    stem = re.sub(r"\.[A-Za-z0-9]+$", "", file_name)
    stem = re.sub(r"^\d{20,}_?", "", stem)
    cut = re.search(r"_Yoshlar", stem)
    if cut and cut.start() > 0:
        stem = stem[: cut.start()]
    elif stem.lower().startswith("yoshlar"):
        stem = ""
    name = re.sub(r"[_\s]+", " ", stem).strip()
    if not name:
        name = f"Hisob raqam …{account_number[-6:]}"
    if currency == "USD" and "USD" not in name.upper():
        name += " (USD)"
    return name[:255]


def _text(value) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _date(value) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = _text(value)
    if not text:
        return None
    for fmt in ("%d.%m.%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text[:10], fmt).date()
        except ValueError:
            continue
    return None


def _decimal(value) -> Decimal | None:
    if value is None:
        return None
    try:
        return Decimal(str(value).replace(" ", "").replace(",", ".")).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None


def budget_items(raw: str | None) -> list[tuple[str, Decimal]]:
    """«4111100;14172225000;4111230;103198100;» -> [(«4111100», 141722250.00), …]."""
    parts = [p.strip() for p in (raw or "").split(";") if p.strip()]
    items = []
    for code, amount in zip(parts[::2], parts[1::2], strict=False):
        if code.isdigit() and amount.isdigit():
            items.append((code, (Decimal(amount) / 100).quantize(Decimal("0.01"))))
    return items


def split_party(raw: str | None) -> tuple[str | None, str | None]:
    """«207215726 Xalq banki 22628000000011577999 01125» -> («207215726», «Xalq banki»)."""
    text = _text(raw)
    if not text:
        return None, None
    match = re.match(r"^(\d{9})\s+(.*)$", text)
    inn, rest = (match.group(1), match.group(2)) if match else (None, text)
    rest = re.sub(r"\s+\d{16,}.*$", "", rest).strip(' "')
    return inn, (rest[:255] or None)


def bank_from_text(text: str | None) -> str | None:
    upper = (text or "")[:200].upper()
    for word, bank in BANK_WORDS:
        if word in upper:
            return bank
    return None


def classify(currency: str, direction: str, kind: str, code: str | None, details: str) -> str:
    low = details.lower()
    if currency == "USD":
        if direction == "out":
            return "usd_conversion" if "конверт" in low else "other_out"
        if kind == "return":
            return "usd_conversion_return"
        if "pq-60" in low and "foiz" not in low and "interes" not in low:
            return "usd_capital"
        interest = any(w in low for w in ("foiz", "interes", "proc"))
        principal = any(w in low for w in ("asosiy", "prin", "osn dolga"))
        # Возврат по кредитному соглашению без указания, проценты это или долг
        if (interest and principal) or (
            not interest and not principal and re.search(r"b\s?k-\s?\d", low)
        ):
            return "usd_repay_mixed"
        if interest:
            return "usd_repay_interest"
        if principal:
            return "usd_repay_principal"
        return "other_in"
    code = code or ""
    if code.startswith("49111"):
        return "deposit_placed" if direction == "out" else "deposit_matured"
    if code.startswith("49113"):
        return "direct_loan" if direction == "out" else "other_in"
    if code.startswith("4821190"):
        if "ustav fond" in low:
            return "venture_capital" if direction == "out" else "other_in"
        if "возмещени" in low and direction == "out":
            return "credit_to_bank"
        # Банк вернул неиспользованные ресурсы; возврат по закупке (лот биржи) — это содержание
        if direction == "in" and kind == "return" and "лот" not in low and "xarid" not in low:
            return "credit_returned"
    for prefix, category in OPEX_PREFIXES:
        if code.startswith(prefix):
            return category
    if code.startswith("4"):
        return "opex_other"
    return "other_in" if direction == "in" else "other_out"


def parse_statement(content: bytes) -> Statement:
    try:
        workbook = load_workbook(BytesIO(content), read_only=True, data_only=True)
    except Exception as exc:  # повреждённый или не Excel-файл
        raise StatementError("bad_file") from exc
    try:
        sheet = workbook.worksheets[0]
        rows = list(sheet.iter_rows(values_only=True))
    finally:
        workbook.close()

    account_number = None
    period: tuple[date | None, date | None] = (None, None)
    header_index = None
    for index, row in enumerate(rows[:30]):
        cells = [_text(c) for c in row]
        for cell in cells:
            if cell and ACCOUNT_RE.match(cell) and account_number is None:
                account_number = cell
            if cell and (match := PERIOD_RE.search(cell)) and period == (None, None):
                period = (_date(match.group(1)), _date(match.group(2)))
        if "ID" in cells and "Сумма" in cells:
            header_index = index
            break
    if header_index is None or account_number is None:
        raise StatementError("not_treasury_statement")

    header = [_text(c) for c in rows[header_index]]
    columns: dict[str, int] = {}
    for title, key in {**REQUIRED_COLUMNS, **OPTIONAL_COLUMNS}.items():
        if title in header:
            columns[key] = header.index(title)
    if any(key not in columns for key in REQUIRED_COLUMNS.values()):
        raise StatementError("not_treasury_statement")

    currency = CURRENCIES.get(account_number[6:9], "UZS")
    statement = Statement(account_number, currency, *period)

    def cell(row, key):
        position = columns.get(key)
        return row[position] if position is not None and position < len(row) else None

    for row in rows[header_index + 1 :]:
        raw_id = cell(row, "id")
        if not isinstance(raw_id, (int, float)) and not (_text(raw_id) or "").isdigit():
            continue
        op_date = _date(cell(row, "date"))
        amount = _decimal(cell(row, "amount"))
        if op_date is None or amount is None:
            continue
        direction = "in" if (_text(cell(row, "doc_type")) or "").lower() == "поступление" else "out"
        kind = KINDS.get((_text(cell(row, "kind")) or "").lower(), "payment")
        details = _text(cell(row, "details")) or ""
        payer, recipient = _text(cell(row, "payer")), _text(cell(row, "recipient"))
        inn, name = split_party(recipient if direction == "out" else payer)
        bank = BANKS_BY_INN.get(inn or "")
        if currency == "USD" and direction == "in":
            bank = bank_from_text(details)
        contract = None
        if match := (DEPOSIT_OUT_RE if direction == "out" else DEPOSIT_IN_RE).search(details):
            contract = "BT" + match.group(1)

        items = budget_items(_text(cell(row, "items")))
        # Несколько статей в одной строке — отдельная запись на каждую
        if len(items) > 1 and sum(a for _, a in items) == amount:
            split = items
        else:
            split = [(items[0][0] if items else None, amount)]
        for line_no, (code, part) in enumerate(split):
            category = classify(currency, direction, kind, code, details)
            statement.lines.append(
                StatementLine(
                    external_id=int(raw_id),
                    line_no=line_no,
                    op_date=op_date,
                    doc_no=_text(cell(row, "doc_no")),
                    kind=kind,
                    direction=direction,
                    amount=part,
                    category=category,
                    budget_code=code,
                    counterparty=name,
                    counterparty_inn=inn,
                    bank=bank
                    if category.startswith(("credit_to", "deposit", "usd_repay"))
                    else None,
                    contract_ref=contract if category.startswith("deposit") else None,
                    payer=payer,
                    recipient=recipient,
                    details=details or None,
                )
            )
    if not statement.lines:
        raise StatementError("empty")
    return statement


def deposit_rate(details: list[str]) -> float | None:
    """Самая частая ставка «под 14.1 %» в назначениях депозитного счёта."""
    rates: dict[float, int] = {}
    for text in details:
        for match in RATE_RE.finditer(text or ""):
            rate = float(match.group(1).replace(",", ".")) / 100
            rates[rate] = rates.get(rate, 0) + 1
    return max(rates, key=rates.get) if rates else None
