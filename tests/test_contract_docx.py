"""Шаблон договора ГПД: заполнение, разбор заполненного файла, сумма прописью. Без БД."""

import io
from datetime import date
from decimal import Decimal

from docx import Document

from src.act.contract_docx import (
    ContractDocData,
    ContractTask,
    format_phone,
    iter_paragraphs,
    parse_contract_docx,
    render_contract_docx,
    replace_in_paragraph,
    short_signature_name,
    uz_amount_words,
)
from src.act.schemas.act_schema import ContractOnboardDTO

DATA = ContractDocData(
    number="15/2026",
    signed_on=date(2026, 10, 1),
    full_name="Karimova Dilnoza Rustamovna qizi",
    passport="AB1234567",
    passport_issued_by="Chilonzor tuman IIB",
    passport_issued_on=date(2020, 5, 7),
    pinfl="61234567890123",
    address="Toshkent shahar, Chilonzor tumani, Bunyodkor ko‘chasi 5-uy",
    phone="+998901234567",
    subject="Jamg‘arma mobil ilovasini ishlab chiqish",
    start_date=date(2026, 10, 1),
    end_date=date(2026, 12, 31),
    amount=Decimal("12500000"),
    tasks=[
        ContractTask("Ilova dizaynini tayyorlash va kelishish.", "Oktabr oyi davomida"),
        ContractTask("Ilovani ishlab chiqish va sinovdan o‘tkazish.", "Har oy yakunida"),
        ContractTask("Hujjatlarni topshirish.", "Shartnoma yakunida"),
    ],
)


def _text(content: bytes) -> str:
    return "\n".join(p.text for p in iter_paragraphs(Document(io.BytesIO(content))))


def test_amount_words():
    assert uz_amount_words(33_250_000) == "o‘ttiz uch million ikki yuz ellik ming"
    assert uz_amount_words(12_500_000) == "o‘n ikki million besh yuz ming"
    assert uz_amount_words(1_001) == "bir ming bir"
    assert uz_amount_words(0) == "nol"


def test_names_and_phone():
    assert short_signature_name("Ahmadjonov Ziyodbek Murodjon o‘g‘li") == "Z.Ahmadjonov"
    assert format_phone("+998941079990") == "+99894 107 99 90"


def test_render_fills_every_key_and_repeats_task_rows():
    content = render_contract_docx(DATA)
    text = _text(content)
    assert "{{" not in text
    assert "№ 15/2026" in text and "“1” oktabr 2026-yil" in text
    assert "Karimova Dilnoza Rustamovna qizi" in text and "D.Karimova" in text
    assert "AB 1234567 Chilonzor tuman IIB (07.05.2020-yilda berilgan)" in text
    assert "2026-yil 1-oktabrdan 2026-yil 31-dekabrgacha (31-dekabr" in text
    assert "12 500 000 (o‘n ikki million besh yuz ming)" in text
    assert "+99890 123 45 67" in text
    for task in DATA.tasks:
        assert task.work in text and task.deadline in text
    # Нет следов образца, по которому сделан шаблон.
    assert "Ahmadjonov" not in text and "33 250 000" not in text


def test_parse_reads_back_a_rendered_contract():
    parsed = parse_contract_docx(render_contract_docx(DATA))
    assert parsed.number == "15/2026"
    assert parsed.signed_on == DATA.signed_on
    assert parsed.full_name == DATA.full_name
    assert parsed.gender == "FEMALE"
    assert parsed.passport == "AB1234567"
    assert parsed.passport_issued_by == DATA.passport_issued_by
    assert parsed.passport_issued_on == DATA.passport_issued_on
    assert parsed.pinfl == DATA.pinfl
    assert parsed.address == DATA.address
    assert parsed.phone == DATA.phone
    assert parsed.subject == DATA.subject
    assert (parsed.start_date, parsed.end_date) == (DATA.start_date, DATA.end_date)
    assert parsed.amount == DATA.amount
    assert [(t.work, t.deadline) for t in parsed.tasks] == [
        (t.work, t.deadline) for t in DATA.tasks
    ]


def test_replace_key_split_across_runs():
    document = Document()
    paragraph = document.add_paragraph()
    for part in ("Ism: {{full", "_na", "me}} tamom"):
        paragraph.add_run(part)
    replace_in_paragraph(paragraph, {"{{full_name}}": "Ali Valiyev"})
    assert paragraph.text == "Ism: Ali Valiyev tamom"


def test_onboard_payload_normalizes_passport():
    payload = ContractOnboardDTO(
        full_name=DATA.full_name,
        pinfl=DATA.pinfl,
        passport="ab 1234567",
        passport_issued_by=DATA.passport_issued_by,
        passport_issued_on=DATA.passport_issued_on,
        address=DATA.address,
        phone=DATA.phone,
        number=DATA.number,
        signed_on=DATA.signed_on,
        subject=DATA.subject,
        start_date=DATA.start_date,
        end_date=DATA.end_date,
        amount=DATA.amount,
        approver_id=1,
        tasks=[{"work": t.work, "deadline": t.deadline} for t in DATA.tasks],
    )
    assert payload.passport == "AB1234567"
