"""Разбор файла импорта сотрудников: Excel (первый лист с узнаваемой шапкой) или Word (таблица).

Шапка ищется в первых строках: строка, где узнано не меньше двух столбцов, и среди них Ф.И.О.
Заголовки сравниваются без регистра, пробелов, знаков и апострофов (uz / ru / en варианты).
Файл к этому моменту уже проверен `read_checked` (тип, размер, макросы, zip-бомба).
"""

import io
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

import docx
from openpyxl import load_workbook

from src.common.responses.exceptions import HrImportNoTableException
from src.hr.enums import EmployeeKind, EmployeeStatus

MAX_ROWS = 2000
HEADER_SCAN_ROWS = 15

# поле → варианты заголовка (после normalize)
HEADER_ALIASES: dict[str, tuple[str, ...]] = {
    "full_name": (
        "fish",
        "fio",
        "fullname",
        "name",
        "xodim",
        "familiyaismisharifi",
        "familiyaismi",
        "фио",
        "фамилияимяотчество",
        "сотрудник",
        "работник",
        "ism",
    ),
    "kind": ("turi", "type", "kind", "тип", "видзанятости", "shtatfhsh", "toifasi"),
    "status": ("holati", "status", "статус", "состояние"),
    "pinfl": ("jshshir", "pinfl", "пинфл", "jshshirpinfl", "shaxsiyraqam", "персональныйномер"),
    "inn": ("stir", "inn", "инн", "tin"),
    "phone": ("telefon", "phone", "телефон", "tel", "telraqami", "mobil", "мобильный"),
    "email": ("email", "elpochta", "pochta", "почта", "электроннаяпочта", "mail"),
    "birth_date": (
        "tugilgansana",
        "tugilgankuni",
        "birthdate",
        "dateofbirth",
        "датарождения",
        "tugilgan",
    ),
    "gender": ("jinsi", "gender", "sex", "пол"),
    "address": ("manzil", "address", "адрес", "yashashmanzili"),
    "department": ("bolim", "department", "отдел", "подразделение", "bolinma", "boshqarma"),
    "position": ("lavozim", "lavozimi", "position", "должность", "jobtitle"),
    "hire_date": (
        "ishgakirgansana",
        "ishgaqabulqilingansana",
        "hiredate",
        "датаприема",
        "датаприеманаработу",
        "qabulqilingan",
        "ishgakirgan",
    ),
    "salary": ("maosh", "oylik", "oylikmaosh", "salary", "оклад", "зарплата", "lavozimmaoshi"),
    "rate": ("stavka", "ставка", "rate", "shtatbirligi"),
    "dismissal_date": (
        "ishdanbushagansana",
        "ishdanboshagansana",
        "dismissaldate",
        "датаувольнения",
        "boshatilgansana",
    ),
    "education": ("malumoti", "malumot", "education", "образование", "mutaxassisligivamalumoti"),
    "notes": ("izoh", "izohlar", "notes", "note", "примечание", "eslatma"),
    "passport_series_number": (
        "pasport",
        "passport",
        "паспорт",
        "pasportseriyasivaraqami",
        "seriyaraqam",
        "серияиномерпаспорта",
        "pasportseriyasi",
    ),
}
_ALIAS_TO_FIELD = {alias: field for field, aliases in HEADER_ALIASES.items() for alias in aliases}

_APOSTROPHES = "ʻʼ'`’‘´"


def normalize(text: object) -> str:
    value = str(text or "").lower()
    for ch in _APOSTROPHES:
        value = value.replace(ch, "")
    value = value.replace("ё", "е")
    return re.sub(r"[\W_]+", "", value, flags=re.UNICODE)


def header_field(text: object) -> str | None:
    key = normalize(text)
    if not key:
        return None
    if key in _ALIAS_TO_FIELD:
        return _ALIAS_TO_FIELD[key]
    # «F.I.Sh. (to‘liq)», «Telefon raqami» — по началу заголовка
    for alias, field in sorted(_ALIAS_TO_FIELD.items(), key=lambda item: -len(item[0])):
        if len(alias) >= 4 and key.startswith(alias):
            return field
    return None


# ---------- значения ----------


def _text(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    text = re.sub(r"\s+", " ", str(value)).strip()
    return text or None


def parse_date(value: object) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    for fmt in ("%d.%m.%Y", "%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError(text)


def parse_kind(value: str) -> EmployeeKind:
    key = normalize(value)
    if key.startswith(("fhsh", "гпд", "fhs", "contract", "договор", "shartnoma", "civil")):
        return EmployeeKind.FHSH
    if key.startswith(("shtat", "штат", "staff", "doimiy", "асос", "asosiy")):
        return EmployeeKind.STAFF
    raise ValueError(value)


def parse_status(value: str) -> EmployeeStatus:
    key = normalize(value)
    if key.startswith(("ishlam", "faol", "работ", "active", "акт")):
        return EmployeeStatus.ACTIVE
    if key.startswith(("tatil", "отпуск", "leave", "декрет", "dekret")):
        return EmployeeStatus.ON_LEAVE
    if key.startswith(("boshag", "уволен", "dismiss", "ishdanbosh")):
        return EmployeeStatus.DISMISSED
    raise ValueError(value)


def parse_gender(value: str) -> str:
    key = normalize(value)
    if key.startswith(("erk", "муж", "male", "m")):
        return "MALE"
    if key.startswith(("ayol", "жен", "female", "f", "ж", "a")):
        return "FEMALE"
    raise ValueError(value)


def parse_salary(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    text = re.sub(r"[^\d.,]", "", str(value)).replace(",", ".")
    if text.count(".") > 1:
        text = text.replace(".", "", text.count(".") - 1)
    try:
        return Decimal(text).quantize(Decimal("0.01"))
    except InvalidOperation as exc:
        raise ValueError(str(value)) from exc


def parse_rate(value: object) -> Decimal | None:
    rate = parse_salary(value)
    if rate is None:
        return None
    if not Decimal("0") < rate <= Decimal("2"):
        raise ValueError(str(value))
    return rate


def parse_pinfl(value: object) -> str:
    digits = re.sub(r"\D", "", _text(value) or "")
    if len(digits) != 14:
        raise ValueError(str(value))
    return digits


def parse_phone(value: object) -> str | None:
    text = _text(value)
    if not text:
        return None
    digits = re.sub(r"\D", "", text)
    if len(digits) == 9:
        return f"+998{digits}"
    if len(digits) == 12 and digits.startswith("998"):
        return f"+{digits}"
    return text[:20]


PARSERS = {
    "birth_date": parse_date,
    "hire_date": parse_date,
    "dismissal_date": parse_date,
    "rate": parse_rate,
    "kind": parse_kind,
    "status": parse_status,
    "gender": parse_gender,
    "salary": parse_salary,
    "pinfl": parse_pinfl,
    "phone": parse_phone,
}
ERROR_TEXT = {
    "birth_date": "Unrecognized date of birth",
    "hire_date": "Unrecognized hire date",
    "dismissal_date": "Unrecognized dismissal date",
    "rate": "Rate must be a number above 0 and up to 2 (1 — full, 0.5 — half)",
    "kind": "Unrecognized employee type (expected staff / FHSH)",
    "status": "Unrecognized status",
    "gender": "Unrecognized gender",
    "salary": "Unrecognized salary amount",
    "pinfl": "PINFL must have 14 digits",
}


def convert_row(cells: dict[str, object], row_number: int) -> tuple[dict, list[str]]:
    """Ячейки строки (поле → значение) → типизированные значения и ошибки."""
    values: dict = {"row": row_number}
    errors: list[str] = []
    for field, raw in cells.items():
        if raw is None or (isinstance(raw, str) and not raw.strip()):
            continue
        parser = PARSERS.get(field)
        try:
            values[field] = parser(raw) if parser else _text(raw)
        except ValueError:
            errors.append(f"{ERROR_TEXT.get(field, 'Unrecognized value')}: {_text(raw)}")
    if values.get("passport_series_number"):
        values["passport_series_number"] = re.sub(
            r"\s", "", values["passport_series_number"]
        ).upper()
    for field, limit in (
        ("full_name", 255),
        ("address", 500),
        ("department", 255),
        ("position", 255),
        ("email", 255),
        ("inn", 20),
        ("education", 255),
        ("notes", 5000),
    ):
        if values.get(field) and len(values[field]) > limit:
            values[field] = values[field][:limit]
    if not values.get("full_name"):
        errors.append("Full name is empty")
    return values, errors


# ---------- таблицы ----------


def _find_header(rows: list[list[object]]) -> tuple[int, dict[int, str], list[str]] | None:
    for index, row in enumerate(rows[:HEADER_SCAN_ROWS]):
        mapping: dict[int, str] = {}
        ignored: list[str] = []
        for col, cell in enumerate(row):
            field = header_field(cell)
            if field and field not in mapping.values():
                mapping[col] = field
            elif _text(cell):
                ignored.append(_text(cell))
        if len(mapping) >= 2 and "full_name" in mapping.values():
            return index, mapping, ignored
    return None


def _table_rows(rows: list[list[object]]):
    found = _find_header(rows)
    if found is None:
        return None
    header_index, mapping, ignored = found
    header = rows[header_index]
    columns = {field: _text(header[col]) or field for col, field in mapping.items()}
    data = []
    for offset, row in enumerate(rows[header_index + 1 :], start=header_index + 2):
        if not any(_text(c) for c in row):
            continue
        cells = {field: row[col] if col < len(row) else None for col, field in mapping.items()}
        # Строка без единой узнанной ячейки (например, только «№») пропускается молча
        if not any(_text(v) for v in cells.values()):
            continue
        data.append((offset, cells))
        if len(data) > MAX_ROWS:
            break
    return columns, ignored, data


def read_xlsx(content: bytes):
    workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    try:
        for sheet in workbook.worksheets:
            rows = []
            for row in sheet.iter_rows(values_only=True, max_row=MAX_ROWS + HEADER_SCAN_ROWS + 1):
                rows.append(list(row))
            parsed = _table_rows(rows)
            if parsed:
                return sheet.title, *parsed
    finally:
        workbook.close()
    raise HrImportNoTableException()


def read_docx(content: bytes):
    document = docx.Document(io.BytesIO(content))
    for number, table in enumerate(document.tables, start=1):
        rows = [
            [cell.text for cell in row.cells] for row in table.rows[: MAX_ROWS + HEADER_SCAN_ROWS]
        ]
        parsed = _table_rows(rows)
        if parsed:
            return f"#{number}", *parsed
    raise HrImportNoTableException()
