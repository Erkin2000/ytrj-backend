"""Договор ГПД (fuqarolik-huquqiy shartnoma) в .docx: заполнение шаблона и разбор готового файла.

Шаблон `templates/contract_template.docx` — договор Фонда, где поля, которые меняются для
каждого исполнителя (в исходнике выделены жёлтым), заменены на `{{ключи}}`:

    {{number}} {{signed_day}} {{signed_month}} {{signed_year}}      № и дата договора
    {{full_name}}                 Ф.И.О. полностью: «Ahmadjonov Ziyodbek Murodjon o‘g‘li»
    {{short_name}}                для подписи: «Z.Ahmadjonov»
    {{passport}} {{passport_issued_by}} {{passport_issued_on}}
    {{pinfl}} {{address}} {{phone}}
    {{subject}}                   предмет (п. 1.1, без слова «vazifasini»)
    {{start_text}} {{end_text}} {{end_day_month}}                   срок (п. 2.1)
    {{amount}} {{amount_words}}                                      сумма (п. 2.2)
    {{task_no}} {{task_work}} {{task_deadline}}   строка таблицы приложения: повторяется на каждую задачу

Шаблон можно править в Word: ключ, разбитый Word'ом на несколько фрагментов текста, всё равно
находится, потому что замена идёт по тексту абзаца целиком.
"""

import copy
import io
import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path

from docx import Document
from docx.document import Document as DocumentType
from docx.enum.text import WD_COLOR_INDEX
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph

from src.act.enums import UZ_MONTHS
from src.act.text import uz_day_month

TEMPLATE = Path(__file__).resolve().parent / "templates" / "contract_template.docx"
BLANK = "______"
TASK_KEYS = ("{{task_no}}", "{{task_work}}", "{{task_deadline}}")


# ---------- тексты ----------

_ONES = ("", "bir", "ikki", "uch", "to‘rt", "besh", "olti", "yetti", "sakkiz", "to‘qqiz")
_TENS = ("", "o‘n", "yigirma", "o‘ttiz", "qirq", "ellik", "oltmish", "yetmish", "sakson", "to‘qson")
_SCALES = ("", "ming", "million", "milliard", "trillion")


def _triple(n: int) -> list[str]:
    hundreds, rest = divmod(n, 100)
    tens, ones = divmod(rest, 10)
    words = []
    if hundreds:
        words += [_ONES[hundreds], "yuz"]
    if tens:
        words.append(_TENS[tens])
    if ones:
        words.append(_ONES[ones])
    return words


def uz_amount_words(value: int) -> str:
    """33 250 000 → «o‘ttiz uch million ikki yuz ellik ming»."""
    if value == 0:
        return "nol"
    words: list[str] = []
    scale = 0
    while value:
        value, part = divmod(value, 1000)
        if part:
            words = _triple(part) + ([_SCALES[scale]] if _SCALES[scale] else []) + words
        scale += 1
    return " ".join(words)


def format_amount(value: Decimal) -> str:
    """33250000 → «33 250 000»."""
    return f"{int(value):,}".replace(",", " ")


def uz_year_date(value: date) -> str:
    """«2026-yil 23-sentyabr»."""
    return f"{value.year}-yil {uz_day_month(value)}"


def short_signature_name(full_name: str) -> str:
    """«Ahmadjonov Ziyodbek Murodjon o‘g‘li» → «Z.Ahmadjonov»."""
    words = full_name.split()
    if len(words) < 2:
        return full_name
    return f"{words[1][:1].upper()}.{words[0]}"


def format_phone(phone: str | None) -> str:
    """«+998941079990» → «+99894 107 99 90», как в шаблоне."""
    digits = re.sub(r"\D", "", phone or "")
    if len(digits) != 12:
        return phone or BLANK
    return f"+{digits[:5]} {digits[5:8]} {digits[8:10]} {digits[10:]}"


# ---------- замена текста в абзацах ----------


def iter_paragraphs(document: DocumentType):
    """Все абзацы документа, включая ячейки таблиц и вложенные таблицы."""
    for element in document.element.body.iter(qn("w:p")):
        yield Paragraph(element, document)


def replace_in_paragraph(paragraph: Paragraph, mapping: dict[str, str]) -> None:
    """Заменяет ключи в тексте абзаца, даже если ключ разбит на несколько w:r.
    Заменённый текст берёт оформление фрагмента, в котором ключ начинается."""
    runs = paragraph.runs
    if not runs:
        return
    for key, value in mapping.items():
        start_at = 0
        while True:
            texts = [r.text for r in runs]
            full = "".join(texts)
            index = full.find(key, start_at)
            if index < 0:
                break
            end = index + len(key)
            offset = 0
            first = last = None
            for i, text in enumerate(texts):
                run_start, run_end = offset, offset + len(text)
                if first is None and index < run_end:
                    first = (i, index - run_start)
                if end <= run_end:
                    last = (i, end - run_start)
                    break
                offset = run_end
            if first is None or last is None:
                break
            fi, fpos = first
            li, lpos = last
            if fi == li:
                runs[fi].text = texts[fi][:fpos] + value + texts[fi][lpos:]
            else:
                runs[fi].text = texts[fi][:fpos] + value
                for i in range(fi + 1, li):
                    runs[i].text = ""
                runs[li].text = texts[li][lpos:]
            start_at = index + len(value)


def clear_highlight(document: DocumentType) -> None:
    for paragraph in iter_paragraphs(document):
        for run in paragraph.runs:
            if run.font.highlight_color == WD_COLOR_INDEX.YELLOW:
                run.font.highlight_color = None


def _cell_set(cell, value: str) -> None:
    """Текст ячейки одним фрагментом с оформлением первого."""
    paragraph = cell.paragraphs[0]
    runs = paragraph.runs
    if runs:
        runs[0].text = value
        for run in runs[1:]:
            run._r.getparent().remove(run._r)
    else:
        paragraph.add_run(value)
    for extra in cell.paragraphs[1:]:
        extra._p.getparent().remove(extra._p)


# ---------- заполнение ----------


@dataclass
class ContractTask:
    work: str
    deadline: str


@dataclass
class ContractDocData:
    number: str
    signed_on: date
    full_name: str
    passport: str | None
    passport_issued_by: str | None
    passport_issued_on: date | None
    pinfl: str | None
    address: str | None
    phone: str | None
    subject: str
    start_date: date
    end_date: date
    amount: Decimal | None
    tasks: list[ContractTask] = field(default_factory=list)


def _passport_text(value: str | None) -> str:
    """«AE6740878» → «AE 6740878»."""
    if not value:
        return BLANK
    value = value.replace(" ", "").upper()
    return f"{value[:2]} {value[2:]}" if re.fullmatch(r"[A-Z]{2}\d{7}", value) else value


def contract_mapping(data: ContractDocData) -> dict[str, str]:
    issued_on = data.passport_issued_on.strftime("%d.%m.%Y") if data.passport_issued_on else BLANK
    amount = int(data.amount) if data.amount is not None else None
    return {
        "{{number}}": data.number,
        "{{signed_day}}": str(data.signed_on.day),
        "{{signed_month}}": UZ_MONTHS[data.signed_on.month - 1],
        "{{signed_year}}": str(data.signed_on.year),
        "{{full_name}}": data.full_name,
        "{{short_name}}": short_signature_name(data.full_name),
        "{{passport}}": _passport_text(data.passport),
        "{{passport_issued_by}}": data.passport_issued_by or BLANK,
        "{{passport_issued_on}}": issued_on,
        "{{pinfl}}": data.pinfl or BLANK,
        "{{address}}": data.address or BLANK,
        "{{phone}}": format_phone(data.phone),
        "{{subject}}": data.subject,
        "{{start_text}}": uz_year_date(data.start_date),
        "{{end_text}}": uz_year_date(data.end_date),
        "{{end_day_month}}": uz_day_month(data.end_date),
        "{{amount}}": format_amount(data.amount) if amount is not None else BLANK,
        "{{amount_words}}": uz_amount_words(amount) if amount is not None else BLANK,
    }


def _task_table(document: DocumentType) -> tuple[Table, int] | None:
    """Таблица приложения и номер строки-образца с ключами задач."""
    for element in document.element.body.iter(qn("w:tbl")):
        table = Table(element, document)
        for index, row in enumerate(table.rows):
            if any("{{task_work}}" in cell.text for cell in row.cells):
                return table, index
    return None


def render_contract_docx(data: ContractDocData, template: Path = TEMPLATE) -> bytes:
    document = Document(str(template))

    found = _task_table(document)
    if found:
        table, index = found
        sample = table.rows[index]._tr
        for number, task in enumerate(data.tasks, start=1):
            row = copy.deepcopy(sample)
            sample.addprevious(row)
            for paragraph in (Paragraph(p, document) for p in row.iter(qn("w:p"))):
                replace_in_paragraph(
                    paragraph,
                    dict(zip(TASK_KEYS, (str(number), task.work, task.deadline), strict=True)),
                )
        sample.getparent().remove(sample)

    mapping = contract_mapping(data)
    for paragraph in iter_paragraphs(document):
        if "{{" in paragraph.text:
            replace_in_paragraph(paragraph, mapping)
    clear_highlight(document)

    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


# ---------- разбор готового договора ----------


@dataclass
class ParsedContract:
    number: str | None = None
    signed_on: date | None = None
    full_name: str | None = None
    gender: str | None = None
    passport: str | None = None
    passport_issued_by: str | None = None
    passport_issued_on: date | None = None
    pinfl: str | None = None
    address: str | None = None
    phone: str | None = None
    subject: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    amount: Decimal | None = None
    tasks: list[ContractTask] = field(default_factory=list)


_APOSTROPHES = str.maketrans({"'": "‘", "`": "‘", "ʻ": "‘", "’": "‘", "ʼ": "‘"})
_INTRO = re.compile(
    r"fuqaro\s+(?P<name>.+?)\s*\(\s*(?P<passport>[A-Z]{2}\s*\d{7})\s+(?P<issued_by>.+?)\s*"
    r"\(\s*(?P<issued_on>\d{2}\.\d{2}\.\d{4})\s*-?\s*yil\s*da\s+berilgan"
)
_SUBJECT = re.compile(r"ko‘ra\s+“?Ijrochi”?\s+(?P<subject>.+?)\s+vazifasini\s+bajarish")
_PERIOD = re.compile(
    r"Shartnoma\s+(?P<y1>\d{4})-yil\s+(?P<d1>\d{1,2})-(?P<m1>[a-z]+?)dan\s+"
    r"(?P<y2>\d{4})-yil\s+(?P<d2>\d{1,2})-(?P<m2>[a-z]+?)gacha"
)
_AMOUNT = re.compile(r"birgalikda\s+(?P<amount>\d[\d\s]*\d|\d)\s*\(")
_NUMBER = re.compile(
    r"№\s*(?P<number>[^\s_][^\s]*)\s+“(?P<day>\d{1,2})”\s+(?P<month>[a-z]+)\s+(?P<year>\d{4})"
)
_PINFL = re.compile(r"JSHSHIR:?\s*(?P<pinfl>\d{14})")
_ADDRESS = re.compile(r"^Manzil:?\s*(?P<address>.+)$")
_PHONE = re.compile(r"^Tel\.?:?\s*(?P<phone>\+?[\d\s()\-]{9,})$")


# Написания, которые встречаются в договорах, кроме официальных из UZ_MONTHS.
_MONTH_ALIASES = {"sentyabr": 9, "oktyabr": 10, "nayabr": 11}


def _month(name: str) -> int | None:
    name = name.lower()
    if name in UZ_MONTHS:
        return UZ_MONTHS.index(name) + 1
    return _MONTH_ALIASES.get(name)


def _uz_date(year: str, day: str, month: str) -> date | None:
    number = _month(month)
    try:
        return date(int(year), number, int(day)) if number else None
    except ValueError:
        return None


def _normalize(text: str) -> str:
    return re.sub(r"[ \t ]+", " ", text).strip()


def parse_contract_docx(content: bytes) -> ParsedContract:
    """Достаёт поля исполнителя и договора из договора, заполненного по шаблону Фонда.
    Чего не нашлось, остаётся None: пользователь дополнит это в форме."""
    document = Document(io.BytesIO(content))
    result = ParsedContract()
    texts = [_normalize(p.text) for p in iter_paragraphs(document)]
    body = " ".join(texts)
    plain = body.translate(_APOSTROPHES)

    if m := _INTRO.search(plain):
        result.full_name = _normalize(m["name"])
        result.passport = m["passport"].replace(" ", "")
        result.passport_issued_by = _normalize(m["issued_by"])
        day, month, year = m["issued_on"].split(".")
        try:
            result.passport_issued_on = date(int(year), int(month), int(day))
        except ValueError:
            pass
    if m := _SUBJECT.search(plain):
        result.subject = _normalize(m["subject"])
    if m := _PERIOD.search(plain):
        result.start_date = _uz_date(m["y1"], m["d1"], m["m1"])
        result.end_date = _uz_date(m["y2"], m["d2"], m["m2"])
    if m := _AMOUNT.search(plain):
        result.amount = Decimal(re.sub(r"\D", "", m["amount"]))
    if m := _NUMBER.search(plain):
        result.number = m["number"]
        result.signed_on = _uz_date(m["year"], m["day"], m["month"])
    if m := _PINFL.search(plain):
        result.pinfl = m["pinfl"]

    # Адрес и телефон исполнителя — в ячейке реквизитов, где стоит JSHSHIR.
    for element in document.element.body.iter(qn("w:tc")):
        cell_lines = [_normalize(Paragraph(p, document).text) for p in element.iter(qn("w:p"))]
        if not any(line.startswith("JSHSHIR") for line in cell_lines):
            continue
        for line in cell_lines:
            if (m := _ADDRESS.match(line)) and not result.address:
                result.address = m["address"]
            elif (m := _PHONE.match(line)) and not result.phone:
                digits = re.sub(r"\D", "", m["phone"])
                result.phone = f"+{digits}" if len(digits) == 12 else m["phone"]
        if not result.full_name:
            result.full_name = next((line for line in cell_lines if line), None)
        break

    if result.full_name:
        result.full_name = result.full_name.translate(_APOSTROPHES)
        tail = result.full_name.lower()
        result.gender = (
            "FEMALE" if tail.endswith("qizi") else "MALE" if tail.endswith("o‘g‘li") else None
        )

    # Таблица приложения: «T/r | Ishlar (xizmatlar) | Bajarish muddati».
    for element in document.element.body.iter(qn("w:tbl")):
        table = Table(element, document)
        rows = table.rows
        if not rows or len(rows[0].cells) < 3:
            continue
        header = " ".join(c.text for c in rows[0].cells).lower()
        if "t/r" not in header or "muddat" not in header:
            continue
        for row in rows[1:]:
            cells = row.cells
            work, deadline = _normalize(cells[1].text), _normalize(cells[2].text)
            if work:
                result.tasks.append(ContractTask(work=work, deadline=deadline))
        break
    return result
