import io
import zipfile

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import text

from src.config import settings
from tests.conftest import data, db_run, db_scalar

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"
CT = '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>'


def ooxml(
    main_part: str = "word/document.xml",
    extra: dict[str, bytes] | None = None,
    content_types: str = CT,
) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr(main_part, "<w:document/>")
        for name, content in (extra or {}).items():
            archive.writestr(name, content)
    return buffer.getvalue()


@pytest.fixture(autouse=True, scope="module")
def hr_env(tmp_path_factory):
    old_key, old_media = settings.HR_ENCRYPTION_KEY, settings.MEDIA_PATH
    settings.HR_ENCRYPTION_KEY = Fernet.generate_key().decode()
    settings.MEDIA_PATH = str(tmp_path_factory.mktemp("media"))
    yield
    settings.HR_ENCRYPTION_KEY, settings.MEDIA_PATH = old_key, old_media

    async def cleanup(session):
        await session.execute(text("DELETE FROM hr_employees WHERE full_name LIKE 'TEST %'"))
        await session.execute(text("DELETE FROM hr_positions WHERE name LIKE 'TEST %'"))
        await session.execute(
            text("UPDATE hr_departments SET parent_id = NULL WHERE name LIKE 'TEST %'")
        )
        await session.execute(text("DELETE FROM hr_departments WHERE name LIKE 'TEST %'"))

    db_run(cleanup)


@pytest.fixture
def hr_manager(api, role_ids):
    headers, me = api.staff(role_id=role_ids["HR_MANAGER"], full_name="TEST HR Manager")
    return headers


@pytest.fixture
def hr_operator(api, role_ids):
    headers, me = api.staff(role_id=role_ids["HR_OPERATOR"], full_name="TEST HR Operator")
    return headers


def make_employee(client, headers, **body):
    body.setdefault("kind", "STAFF")
    body.setdefault("full_name", "TEST Xodim")
    r = client.post("/api/v1/hr/employees", headers=headers, json=body)
    assert r.status_code == 201, r.text
    return data(r)


def test_hr_roles_carry_hr_permissions(client, hr_manager, hr_operator):
    manager = set(data(client.get("/api/v1/auth/me", headers=hr_manager))["permissions"])
    operator = set(data(client.get("/api/v1/auth/me", headers=hr_operator))["permissions"])
    assert {"hr_employees.create", "hr_pii.read", "hr_settings.update"} <= manager
    assert "hr_employees.read" in operator and "hr_files.create" in operator
    assert not {"hr_pii.read", "hr_pii.update", "hr_employees.delete"} & operator


def test_applicant_has_no_hr_access(api, client):
    login, _ = api.sso_login()
    assert client.get("/api/v1/hr/employees", headers=login["headers"]).status_code == 403


def test_departments_positions_and_portfolio(client, hr_manager):
    r = client.post("/api/v1/hr/departments", headers=hr_manager, json={"name": "TEST Moliya"})
    assert r.status_code == 201, r.text
    parent = data(r)
    child = data(
        client.post(
            "/api/v1/hr/departments",
            headers=hr_manager,
            json={"name": "TEST Buxgalteriya", "parent_id": parent["id"]},
        )
    )
    r = client.patch(
        f"/api/v1/hr/departments/{parent['id']}",
        headers=hr_manager,
        json={"parent_id": child["id"]},
    )
    assert r.status_code == 400 and r.json()["code"] == "hr_department_cycle"

    position = data(
        client.post(
            "/api/v1/hr/positions",
            headers=hr_manager,
            json={"name": "TEST Bosh mutaxassis", "department_id": parent["id"]},
        )
    )
    assert position["department"]["id"] == parent["id"]

    employee = make_employee(
        client,
        hr_manager,
        full_name="TEST Aliyev Vali",
        department_id=parent["id"],
        position_id=position["id"],
        hire_date="2025-03-01",
        education=[{"institution": "TDIU", "specialty": "Moliya", "end_year": 2018}],
        languages=[{"language": "Ingliz tili", "level": "B2"}],
        duties=["Moliyaviy hisobotlar tayyorlash", "Byudjet nazorati"],
    )
    assert employee["department"]["name"] == "TEST Moliya"
    assert employee["education"][0]["institution"] == "TDIU"

    r = client.delete(f"/api/v1/hr/departments/{parent['id']}", headers=hr_manager)
    assert r.status_code == 409

    listing = data(
        client.get("/api/v1/hr/employees?kind=STAFF&q=TEST Aliyev&per_page=10", headers=hr_manager)
    )
    assert [e["id"] for e in listing["items"]] == [employee["id"]]
    assert not data(client.get("/api/v1/hr/employees?kind=FHSH&q=TEST Aliyev", headers=hr_manager))[
        "items"
    ]

    departments = {
        d["id"]: d for d in data(client.get("/api/v1/hr/departments", headers=hr_manager))
    }
    assert departments[parent["id"]]["employee_count"] == 1

    r = client.patch(
        f"/api/v1/hr/employees/{employee['id']}",
        headers=hr_manager,
        json={"duties": ["Yagona vazifa"], "status": "ON_LEAVE"},
    )
    assert r.status_code == 200, r.text
    assert data(r)["duties"] == ["Yagona vazifa"] and data(r)["status"] == "ON_LEAVE"


def test_passport_encrypted_masked_and_audited(client, hr_manager, hr_operator):
    employee = make_employee(client, hr_manager, full_name="TEST Pasport Egasi")
    eid = employee["id"]
    r = client.put(
        f"/api/v1/hr/employees/{eid}/passport",
        headers=hr_manager,
        json={"series_number": "aa1234567", "issued_by": "Toshkent IIB", "issued_on": "2020-05-01"},
    )
    assert r.status_code == 200, r.text
    assert data(r) == {
        "has_passport": True,
        "series_number_masked": "AA*****67",
        "expires_on": None,
    }

    stored = db_scalar(
        text("SELECT series_number_enc FROM hr_employee_passports WHERE employee_id = :id"),
        {"id": eid},
    )
    assert stored and "AA1234567" not in stored

    portfolio = data(client.get(f"/api/v1/hr/employees/{eid}/portfolio", headers=hr_manager))
    assert portfolio["passport"]["series_number_masked"] == "AA*****67"

    full = data(client.get(f"/api/v1/hr/employees/{eid}/passport", headers=hr_manager))
    assert full["series_number"] == "AA1234567" and full["issued_on"] == "2020-05-01"
    audit = data(client.get(f"/api/v1/hr/employees/{eid}/audit", headers=hr_manager))["items"]
    assert {"PII_VIEW", "PII_UPDATE", "EMPLOYEE_CREATE"} <= {a["action"] for a in audit}

    # Оператор: без паспорта ни в портфолио, ни отдельным запросом.
    portfolio = data(client.get(f"/api/v1/hr/employees/{eid}/portfolio", headers=hr_operator))
    assert portfolio["passport"] is None and portfolio["files"] == []
    assert (
        client.get(f"/api/v1/hr/employees/{eid}/passport", headers=hr_operator).status_code == 403
    )
    assert client.delete(f"/api/v1/hr/employees/{eid}", headers=hr_operator).status_code == 403


def test_passport_needs_encryption_key(client, hr_manager):
    employee = make_employee(client, hr_manager, full_name="TEST Kalitsiz")
    key, settings.HR_ENCRYPTION_KEY = settings.HR_ENCRYPTION_KEY, ""
    try:
        r = client.put(
            f"/api/v1/hr/employees/{employee['id']}/passport",
            headers=hr_manager,
            json={"series_number": "AB7654321"},
        )
        assert r.status_code == 503 and r.json()["code"] == "hr_encryption_not_configured"
    finally:
        settings.HR_ENCRYPTION_KEY = key


def test_unique_pinfl_and_refs(client, hr_manager):
    make_employee(client, hr_manager, full_name="TEST Birinchi", pinfl="99999000000009")
    r = client.post(
        "/api/v1/hr/employees",
        headers=hr_manager,
        json={"kind": "FHSH", "full_name": "TEST Ikkinchi", "pinfl": "99999000000009"},
    )
    assert r.status_code == 409 and r.json()["code"] == "hr_employee_pinfl_taken"
    r = client.post(
        "/api/v1/hr/employees",
        headers=hr_manager,
        json={"kind": "FHSH", "full_name": "TEST Ikkinchi", "contract_id": 987654321},
    )
    assert r.status_code == 404 and r.json()["code"] == "hr_contract_not_found"


@pytest.mark.parametrize(
    ("name", "content", "content_type", "code"),
    [
        ("fake.pdf", b"MZ\x90\x00not a pdf", "application/pdf", "hr_invalid_file"),
        (
            "macro.xlsm",
            ooxml("xl/workbook.xml"),
            "application/vnd.ms-excel.sheet.macroEnabled.12",
            "hr_invalid_file",
        ),
        (
            "macro.docx",
            ooxml(extra={"word/vbaProject.bin": b"\x00" * 10}),
            "application/octet-stream",
            "hr_invalid_file",
        ),
        ("wrong.docx", ooxml("xl/workbook.xml"), "application/octet-stream", "hr_invalid_file"),
        (
            "bomb.docx",
            ooxml(extra={"word/media/big.bin": b"\x00" * 5_000_000}),
            "application/octet-stream",
            "hr_invalid_file",
        ),
        ("old.doc", b"\xd0\xcf\x11\xe0" + b"\x00" * 100, "application/msword", "hr_invalid_file"),
    ],
)
def test_unsafe_uploads_rejected(client, hr_manager, name, content, content_type, code):
    employee = make_employee(client, hr_manager, full_name=f"TEST Fayl {name}")
    r = client.post(
        f"/api/v1/hr/employees/{employee['id']}/files",
        headers=hr_manager,
        files={"file": (name, content, content_type)},
        data={"category": "OTHER"},
    )
    assert r.status_code == 400, r.text
    assert r.json()["code"] == code


def test_files_upload_download_delete(client, hr_manager, hr_operator):
    employee = make_employee(client, hr_manager, full_name="TEST Diplom Egasi")
    eid = employee["id"]
    r = client.post(
        f"/api/v1/hr/employees/{eid}/files",
        headers=hr_operator,
        files={"file": ("../../etc/diplom.pdf", PDF, "application/pdf")},
        data={"category": "DIPLOMA", "title": "Bakalavr diplomi"},
    )
    assert r.status_code == 201, r.text
    record = data(r)
    assert record["file_name"] == "diplom.pdf" and record["category"] == "DIPLOMA"

    docx = client.post(
        f"/api/v1/hr/employees/{eid}/files",
        headers=hr_manager,
        files={"file": ("obyektivka.docx", ooxml(), "application/octet-stream")},
        data={"category": "OBJECTIVE"},
    )
    assert docx.status_code == 201, docx.text

    r = client.get(f"/api/v1/hr/employees/{eid}/files/{record['id']}", headers=hr_operator)
    assert r.status_code == 200 and r.content == PDF

    portfolio = data(client.get(f"/api/v1/hr/employees/{eid}/portfolio", headers=hr_manager))
    assert {f["category"] for f in portfolio["files"]} == {"DIPLOMA", "OBJECTIVE"}

    assert (
        client.delete(f"/api/v1/hr/employees/{eid}/files/{record['id']}", headers=hr_operator)
    ).status_code == 403
    r = client.delete(f"/api/v1/hr/employees/{eid}/files/{record['id']}", headers=hr_manager)
    assert r.status_code == 200
    assert (
        client.get(
            f"/api/v1/hr/employees/{eid}/files/{record['id']}", headers=hr_manager
        ).status_code
        == 404
    )

    actions = [
        a["action"]
        for a in data(client.get(f"/api/v1/hr/employees/{eid}/audit", headers=hr_manager))["items"]
    ]
    assert {"FILE_UPLOAD", "FILE_DOWNLOAD", "FILE_DELETE"} <= set(actions)


def test_photo(client, hr_manager):
    from tests.conftest import png_bytes

    employee = make_employee(client, hr_manager, full_name="TEST Rasmli")
    r = client.put(
        f"/api/v1/hr/employees/{employee['id']}/photo",
        headers=hr_manager,
        files={"file": ("me.png", png_bytes(), "image/png")},
    )
    assert r.status_code == 200 and data(r)["has_photo"] is True
    r = client.get(f"/api/v1/hr/employees/{employee['id']}/photo", headers=hr_manager)
    assert r.status_code == 200 and r.content == png_bytes()
    r = client.put(
        f"/api/v1/hr/employees/{employee['id']}/photo",
        headers=hr_manager,
        files={"file": ("doc.pdf", PDF, "application/pdf")},
    )
    assert r.status_code == 400


def test_assign_role_creates_links_and_revokes(client, superadmin, role_ids, hr_manager):
    pinfl = "31212199900078"

    async def drop_user(session):
        await session.execute(text("DELETE FROM users WHERE pinfl = :p"), {"p": pinfl})

    db_run(drop_user)
    no_pinfl = make_employee(client, hr_manager, full_name="TEST Role NoPinfl")
    r = client.put(
        f"/api/v1/hr/employees/{no_pinfl['id']}/role",
        json={"role_id": role_ids["HR_OPERATOR"]},
        headers=superadmin,
    )
    assert r.status_code == 400, r.text

    employee = make_employee(client, hr_manager, full_name="TEST Role Person", pinfl=pinfl)
    # HR без прав на пользователей роль не выдаёт
    r = client.put(
        f"/api/v1/hr/employees/{employee['id']}/role",
        json={"role_id": role_ids["HR_OPERATOR"]},
        headers=hr_manager,
    )
    assert r.status_code == 403, r.text
    assert db_scalar(text("SELECT count(*) FROM users WHERE pinfl = :p"), {"p": pinfl}) == 0

    r = client.put(
        f"/api/v1/hr/employees/{employee['id']}/role",
        json={"role_id": role_ids["HR_OPERATOR"]},
        headers=superadmin,
    )
    assert r.status_code == 200, r.text
    user_id = data(r)["user_id"]
    assert user_id
    user = data(client.get(f"/api/v1/users/{user_id}", headers=superadmin))
    assert user["username"] == f"xodim.{pinfl}"
    assert user["role"]["code"] == "HR_OPERATOR"

    r = client.put(
        f"/api/v1/hr/employees/{employee['id']}/role",
        json={"role_id": role_ids["HR_MANAGER"]},
        headers=superadmin,
    )
    assert data(r)["user_id"] == user_id
    assert data(client.get(f"/api/v1/users/{user_id}", headers=superadmin))["role"]["code"] == "HR_MANAGER"

    r = client.put(f"/api/v1/hr/employees/{employee['id']}/role", json={"role_id": None}, headers=superadmin)
    assert r.status_code == 200, r.text
    assert data(client.get(f"/api/v1/users/{user_id}", headers=superadmin))["role"] is None

    db_run(drop_user)
