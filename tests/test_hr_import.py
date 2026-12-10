import io
from datetime import date

import docx
import pytest
from cryptography.fernet import Fernet
from openpyxl import Workbook
from sqlalchemy import text

from src.config import settings
from tests.conftest import data, db_run, db_scalar

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@pytest.fixture(autouse=True, scope="module")
def hr_env(tmp_path_factory):
    old_key, old_media = settings.HR_ENCRYPTION_KEY, settings.MEDIA_PATH
    settings.HR_ENCRYPTION_KEY = Fernet.generate_key().decode()
    settings.MEDIA_PATH = str(tmp_path_factory.mktemp("media"))
    yield
    settings.HR_ENCRYPTION_KEY, settings.MEDIA_PATH = old_key, old_media

    async def cleanup(session):
        await session.execute(text("DELETE FROM hr_employees WHERE full_name LIKE 'TESTI %'"))
        await session.execute(text("DELETE FROM hr_positions WHERE name LIKE 'TESTI %'"))
        await session.execute(text("DELETE FROM hr_departments WHERE name LIKE 'TESTI %'"))

    db_run(cleanup)


@pytest.fixture
def hr_manager(api, role_ids):
    headers, _ = api.staff(role_id=role_ids["HR_MANAGER"], full_name="TEST HR Manager")
    return headers


@pytest.fixture
def hr_operator(api, role_ids):
    headers, _ = api.staff(role_id=role_ids["HR_OPERATOR"], full_name="TEST HR Operator")
    return headers


def xlsx(rows: list[list]) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Xodimlar"
    for row in rows:
        sheet.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def word(rows: list[list[str]]) -> bytes:
    document = docx.Document()
    document.add_paragraph("Xodimlar roʻyxati")
    table = document.add_table(rows=len(rows), cols=len(rows[0]))
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            table.cell(r, c).text = value
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def preview(client, headers, content: bytes, name: str, content_type: str):
    return client.post(
        "/api/v1/hr/import/preview", headers=headers, files={"file": (name, content, content_type)}
    )


def test_excel_import_preview_and_commit(client, hr_manager):
    content = xlsx(
        [
            ["Xodimlar roʻyxati (2026)"],
            [
                "№",
                "F.I.Sh.",
                "JShShIR",
                "Lavozimi",
                "Boʻlim",
                "Telefon raqami",
                "Ishga kirgan sana",
                "Turi",
                "Pasport",
                "Izoh",
            ],
            [
                1,
                "TESTI Karimov Anvar",
                "99999111000001",
                "TESTI Yurist",
                "TESTI Huquq",
                "90 123 45 67",
                date(2024, 2, 1),
                "Shtat",
                "aa1234567",
                "x",
            ],
            [
                2,
                "TESTI Saidova Malika",
                99999111000002,
                "TESTI Yurist",
                "TESTI Huquq",
                "+998 91 765 43 21",
                "15.09.2023",
                "FHSH",
                "",
                "",
            ],
            [3, "", "99999111000003", "", "", "", "", "", "", ""],
            [4, "TESTI Xato Sana", "123", "", "", "", "32.13.2020", "", "", ""],
        ]
    )
    r = preview(client, hr_manager, content, "xodimlar.xlsx", XLSX)
    assert r.status_code == 200, r.text
    result = data(r)
    assert result["sheet"] == "Xodimlar"
    assert result["columns"]["full_name"] == "F.I.Sh." and result["columns"]["hire_date"]
    assert result["ignored_columns"] == ["№"] and result["columns"]["notes"] == "Izoh"
    rows = {row["row"]: row for row in result["rows"]}
    assert rows[3]["action"] == "create" and rows[3]["phone"] == "+998901234567"
    assert rows[3]["hire_date"] == "2024-02-01" and rows[3]["kind"] == "STAFF"
    assert rows[3]["passport_series_number"] == "AA1234567"
    assert rows[4]["pinfl"] == "99999111000002" and rows[4]["kind"] == "FHSH"
    assert rows[4]["hire_date"] == "2023-09-15"
    assert rows[5]["action"] == "skip" and "Full name is empty" in rows[5]["errors"]
    assert rows[6]["action"] == "skip" and len(rows[6]["errors"]) == 2
    assert result["new_departments"] == ["TESTI Huquq"]
    assert result["new_positions"] == ["TESTI Yurist"]

    good = [
        {k: v for k, v in row.items() if k not in {"action", "match", "errors", "warnings"}}
        for row in result["rows"]
        if row["action"] != "skip"
    ]
    r = client.post("/api/v1/hr/import/commit", headers=hr_manager, json={"rows": good})
    assert r.status_code == 200, r.text
    outcome = data(r)
    assert outcome["created"] == 2 and outcome["updated"] == 0 and not outcome["skipped"]
    assert outcome["created_departments"] == ["TESTI Huquq"]

    employees = data(
        client.get("/api/v1/hr/employees?q=TESTI&status=ACTIVE&per_page=50", headers=hr_manager)
    )["items"]
    karimov = next(e for e in employees if e["full_name"] == "TESTI Karimov Anvar")
    assert karimov["department"]["name"] == "TESTI Huquq"
    assert karimov["position"]["name"] == "TESTI Yurist"
    passport = data(
        client.get(f"/api/v1/hr/employees/{karimov['id']}/passport", headers=hr_manager)
    )
    assert passport["series_number"] == "AA1234567"

    # Повторный импорт: найден по ПИНФЛ — обновление, пустые ячейки не стирают данные
    r = preview(
        client,
        hr_manager,
        xlsx([["FIO", "PINFL", "Email"], ["TESTI Karimov Anvar", "99999111000001", "a@b.uz"]]),
        "again.xlsx",
        XLSX,
    )
    row = data(r)["rows"][0]
    assert row["action"] == "update" and row["match"]["employee_id"] == karimov["id"]
    payload = {k: v for k, v in row.items() if k not in {"action", "match", "errors", "warnings"}}
    outcome = data(
        client.post("/api/v1/hr/import/commit", headers=hr_manager, json={"rows": [payload]})
    )
    assert outcome["updated"] == 1
    updated = data(client.get(f"/api/v1/hr/employees/{karimov['id']}", headers=hr_manager))
    assert updated["email"] == "a@b.uz" and updated["department"]["name"] == "TESTI Huquq"


def test_word_table_import(client, hr_manager):
    content = word(
        [
            ["Ф.И.О.", "ПИНФЛ", "Должность", "Дата приёма"],
            ["TESTI Rahimov Bobur", "99999111000011", "TESTI Ekspert", "01.10.2025"],
        ]
    )
    r = preview(client, hr_manager, content, "royxat.docx", DOCX)
    assert r.status_code == 200, r.text
    result = data(r)
    assert result["source"] == "docx" and result["sheet"] == "#1"
    row = result["rows"][0]
    assert row["full_name"] == "TESTI Rahimov Bobur" and row["hire_date"] == "2025-10-01"


def test_import_rejects_files_without_table(client, hr_manager):
    r = preview(client, hr_manager, word([["Salom", "Dunyo"], ["a", "b"]]), "x.docx", DOCX)
    assert r.status_code == 400 and r.json()["code"] == "hr_import_no_table"
    r = preview(client, hr_manager, b"%PDF-1.4 x", "x.pdf", "application/pdf")
    assert r.status_code == 400 and r.json()["code"] == "hr_invalid_file"


def test_operator_import_limits(client, hr_operator):
    content = xlsx(
        [
            ["F.I.Sh.", "JShShIR", "Pasport"],
            ["TESTI Operator Kiritgan", "99999111000021", "AB7654321"],
        ]
    )
    row = data(preview(client, hr_operator, content, "o.xlsx", XLSX))["rows"][0]
    assert row["passport_series_number"] is None
    assert any("Passport is ignored" in w for w in row["warnings"])
    payload = {k: v for k, v in row.items() if k not in {"action", "match", "errors", "warnings"}}
    r = client.post(
        "/api/v1/hr/import/commit",
        headers=hr_operator,
        json={
            "rows": [{**payload, "passport_series_number": "AB7654321"}],
            "create_missing_refs": False,
        },
    )
    assert r.status_code == 200, r.text
    employee_id = db_scalar(text("SELECT id FROM hr_employees WHERE pinfl = '99999111000021'"))
    assert (
        db_scalar(
            text("SELECT count(*) FROM hr_employee_passports WHERE employee_id = :id"),
            {"id": employee_id},
        )
        == 0
    )

    r = client.post(
        "/api/v1/hr/import/commit",
        headers=hr_operator,
        json={
            "rows": [{"row": 2, "full_name": "TESTI Yangi", "department": "TESTI Yoʻq boʻlim"}],
            "create_missing_refs": False,
        },
    )
    assert data(r)["skipped"][0]["errors"] == ["Not in the directory: TESTI Yoʻq boʻlim"]


def test_import_rate_education_notes_dismissal(client, hr_manager):
    content = xlsx(
        [
            [
                "F.I.Sh.",
                "JSHSHIR",
                "Stavka",
                "Ma'lumoti",
                "Izoh",
                "Holati",
                "Ishdan bo'shagan sana",
            ],
            [
                "TESTI Yarim Stavka",
                "99999111000011",
                "0,5",
                "Oliy, TDIU",
                "Tug'ilgan joyi: X",
                "",
                "",
            ],
            ["TESTI Ketgan Xodim", "99999111000012", 1, "", "", "Ishdan bo'shagan", "04.11.2026"],
            ["TESTI Xato Stavka", "99999111000013", "3", "", "", "", ""],
        ]
    )
    result = data(preview(client, hr_manager, content, "stavka.xlsx", XLSX))
    half, gone, bad = result["rows"]
    assert half["rate"] == "0.50" and half["education"] == "Oliy, TDIU"
    assert half["notes"] == "Tug'ilgan joyi: X"
    assert gone["status"] == "DISMISSED" and gone["dismissal_date"] == "2026-11-04"
    assert bad["action"] == "skip" and bad["errors"]

    rows = [
        {k: v for k, v in r.items() if k not in {"action", "match", "errors", "warnings"}}
        for r in (half, gone)
    ]
    outcome = data(client.post("/api/v1/hr/import/commit", headers=hr_manager, json={"rows": rows}))
    assert outcome["created"] == 2
    employees = data(client.get("/api/v1/hr/employees?q=TESTI&per_page=50", headers=hr_manager))[
        "items"
    ]
    half_id = next(e["id"] for e in employees if e["full_name"] == "TESTI Yarim Stavka")
    card = data(client.get(f"/api/v1/hr/employees/{half_id}", headers=hr_manager))
    assert card["rate"] == "0.50" and card["notes"] == "Tug'ilgan joyi: X"
    assert card["education"][0]["institution"] == "Oliy, TDIU"
