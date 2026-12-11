"""Один человек — две учётки: проверка ПИНФЛ, предупреждение о похожей учётке при регистрации
по договору, отчёт о дубликатах, слияние учёток и смежные защиты."""

import random
from datetime import date

import pytest
from sqlalchemy import text

from src.account.identity import MatchReason, is_strong, match_reasons, pinfl_distance
from src.common.validators import is_valid_pinfl, pinfl_check_digit
from tests.conftest import data, db_run, db_scalar, tr
from tests.test_acts import CONTRACTS, Team

USERS = "/api/v1/users"


def surname() -> str:
    return "TESTDUP" + "".join(random.choices("abcdefghijklmnopqrstuvwxyz", k=8))


def near_pinfl(pinfl: str) -> str:
    """Другой верный ПИНФЛ с той же датой рождения (первые 7 цифр)."""
    while True:
        first13 = pinfl[:7] + "".join(random.choices("0123456789", k=6))
        candidate = first13 + str(pinfl_check_digit(first13))
        if (
            candidate != pinfl
            and db_scalar(text("SELECT id FROM users WHERE pinfl = :p"), {"p": candidate}) is None
        ):
            return candidate


def typo_pinfl(pinfl: str) -> str:
    """Тот же ПИНФЛ с неверной контрольной цифрой."""
    return pinfl[:13] + str((int(pinfl[13]) + 1) % 10)


@pytest.fixture
def team(api, role_ids):
    helper = Team(api, role_ids)
    helper.employee_ids: list[int] = []
    try:
        yield helper
    finally:
        helper.cleanup()
        if helper.employee_ids:

            async def run(session):
                await session.execute(
                    text("DELETE FROM hr_employees WHERE id = ANY(:ids)"),
                    {"ids": helper.employee_ids},
                )

            db_run(run)


def contractor(api, role_ids, full_name: str, phone: str | None = None, pinfl: str | None = None):
    pinfl = pinfl or api.fresh_pinfl()
    body = {"pinfl": pinfl, "role_id": role_ids["CONTRACTOR"], "full_name": full_name}
    if phone:
        body["phone"] = phone
    r = api.create_user(**body)
    assert r.status_code == 201, r.text
    return data(r)


def onboard_payload(api, team, full_name: str, pinfl: str, **extra) -> dict:
    return {
        "full_name": full_name,
        "gender": "MALE",
        "pinfl": pinfl,
        "passport": "AD1234520",
        "passport_issued_by": "Yunusobod tuman IIB",
        "passport_issued_on": "2021-05-07",
        "address": "Toshkent shahar, Yunusobod tumani, 14-daha 30-uy",
        "phone": "+998950760800",
        "position": "Backend",
        "number": f"TEST-{api.username()}",
        "signed_on": "2026-09-23",
        "subject": "Server qismini ishlab chiqish",
        "start_date": "2026-09-23",
        "end_date": "2026-12-31",
        "amount": "10000000",
        "approver_id": team.approver_me["id"],
        "tasks": [{"work": "API ishlab chiqish.", "deadline": "Dekabr"}],
        **extra,
    }


# ---------- чистые функции ----------


def test_pinfl_checksum_and_matching():
    # Реальный случай: в договоре ПИНФЛ набран со сдвигом цифр.
    assert is_valid_pinfl("51305016520062")
    assert not is_valid_pinfl("51305010165200")
    assert not is_valid_pinfl("5130501652006")
    assert not is_valid_pinfl("5130501652006x")
    assert pinfl_distance("12345678901234", "12345678901243") == 1
    reasons = match_reasons(
        "51305016520062",
        "MAMADIYEV ERKIN SHOVQIDDINOVICH",
        "+998934914423",
        "51305010165200",
        "Mamadiyev Erkin Shovqiddinovcih",
        "+998950760800",
    )
    assert reasons == [MatchReason.PINFL_NEAR, MatchReason.NAME] and is_strong(reasons)
    # Тёзки с разными датами рождения — слабое совпадение; только телефон — не совпадение.
    weak = match_reasons(
        "30101900000011", "Karimov Aziz", None, "51305016520062", "Aziz Karimov", None
    )
    assert weak == [MatchReason.NAME] and not is_strong(weak)
    assert match_reasons(None, "A B", "+998901112233", None, "C D", "901112233") == []


# ---------- регистрация по договору ----------


def test_onboarding_rejects_typo_and_offers_existing_account(api, team, role_ids):
    name = f"{surname()} Erkin Shovqiddinovich"
    real = contractor(api, role_ids, name.upper(), phone="+998934914423")

    # Опечатка в ПИНФЛ (не сходится контрольная цифра) — сразу ошибка.
    payload = onboard_payload(api, team, name, typo_pinfl(real["pinfl"]))
    r = team.c.post(f"{CONTRACTS}/onboard", headers=api.superadmin, json=payload)
    assert r.status_code == 400 and r.json()["code"] == "pinfl_checksum", r.text

    # Верный, но другой ПИНФЛ того же человека: не создаём вторую учётку молча.
    near = near_pinfl(real["pinfl"])
    payload = onboard_payload(api, team, name, near)
    r = team.c.post(f"{CONTRACTS}/onboard", headers=api.superadmin, json=payload)
    assert r.status_code == 409 and r.json()["code"] == "contractor_possible_duplicate", r.text

    # Разбор .docx показывает похожую учётку и что ПИНФЛ в файле с ошибкой.
    from src.act.contract_docx import ContractDocData, ContractTask, render_contract_docx

    docx = render_contract_docx(
        ContractDocData(
            number="TEST-DOCX",
            signed_on=date(2026, 9, 23),
            full_name=name,
            passport="AD1234520",
            passport_issued_by="Yunusobod tuman IIB",
            passport_issued_on=date(2021, 5, 7),
            pinfl=typo_pinfl(near),
            address="Toshkent",
            phone="+998950760800",
            subject="Server qismi",
            start_date=date(2026, 9, 23),
            end_date=date(2026, 12, 31),
            amount=None,
            tasks=[ContractTask(work="API", deadline="Dekabr")],
        )
    )
    r = team.c.post(
        f"{CONTRACTS}/parse-docx",
        headers=api.superadmin,
        files={"file": ("c.docx", docx, "application/octet-stream")},
    )
    assert r.status_code == 200, r.text
    parsed = data(r)
    assert parsed["pinfl_valid"] is False and parsed["existing_user_id"] is None
    match = next(u for u in parsed["possible_duplicates"] if u["id"] == real["id"])
    assert match["strong"] and "PINFL_NEAR" in match["reasons"] and "NAME" in match["reasons"]

    # То же для формы, заполненной вручную.
    r = team.c.get(
        f"{CONTRACTS}/onboard/similar",
        headers=api.superadmin,
        params={"pinfl": near, "full_name": name, "phone": "+998950760800"},
    )
    assert r.status_code == 200, r.text
    assert any(u["id"] == real["id"] and u["strong"] for u in data(r))
    assert team.c.get(f"{CONTRACTS}/onboard/similar", headers=team.contractor).status_code == 403

    # Оформить на найденную учётку: договор и карточка — на неё, ПИНФЛ карточки — её.
    payload = onboard_payload(api, team, name, near, existing_user_id=real["id"])
    r = team.c.post(f"{CONTRACTS}/onboard", headers=api.superadmin, json=payload)
    assert r.status_code == 201, r.text
    result = data(r)
    team.contract_ids.append(result["contract"]["id"])
    team.employee_ids.append(result["employee_id"])
    assert result["user_id"] == real["id"] and not result["user_created"]
    assert result["contract"]["contractor"]["id"] == real["id"]
    card_pinfl = db_scalar(
        text("SELECT pinfl FROM hr_employees WHERE id = :id"), {"id": result["employee_id"]}
    )
    assert card_pinfl == real["pinfl"]

    # Исполнитель видит договор у себя (то, чего не было у Erkin).
    login, _ = api.sso_login(real["pinfl"], full_name=name)
    r = team.c.get("/api/v1/my/contracts", headers=login["headers"])
    assert r.status_code == 200, r.text
    assert result["contract"]["id"] in [c["id"] for c in data(r)["items"]]

    # Это правда другой человек — создать новую учётку можно, но только явно.
    other = near_pinfl(real["pinfl"])
    payload = onboard_payload(api, team, name, other, confirm_new=True)
    r = team.c.post(f"{CONTRACTS}/onboard", headers=api.superadmin, json=payload)
    assert r.status_code == 201, r.text
    created = data(r)
    team.contract_ids.append(created["contract"]["id"])
    team.employee_ids.append(created["employee_id"])
    api.remember_user(created["user_id"])
    assert created["user_created"]


@pytest.fixture
def hr_registrar(api, client, superadmin):
    """Кадровик с правом регистрировать по договору, но без acts.* — как в проде."""
    code = "TEST_DUP_REGISTRAR"
    body = {
        "code": code,
        "translations": tr("TEST Регистратор", "TEST Roʻyxatchi", "TEST Registrar"),
        "permissions": ["contracts.create", "hr_employees.create", "hr_pii.update"],
    }
    r = client.post("/api/v1/roles", headers=superadmin, json=body)
    assert r.status_code == 201, r.text
    try:
        headers, _ = api.staff(role_id=data(r)["id"], full_name="TEST Registrar")
        yield headers
    finally:

        async def run(session):
            await session.execute(
                text("DELETE FROM users WHERE role_id = (SELECT id FROM roles WHERE code = :c)"),
                {"c": code},
            )
            await session.execute(text("DELETE FROM roles WHERE code = :c"), {"c": code})

        db_run(run)


def test_onboarding_by_non_superuser_gives_contractor_access(api, team, hr_registrar):
    name = f"{surname()} Dilshod"
    pinfl = api.fresh_pinfl()
    payload = onboard_payload(api, team, name, pinfl)
    r = team.c.post(f"{CONTRACTS}/onboard", headers=hr_registrar, json=payload)
    assert r.status_code == 201, r.text
    result = data(r)
    team.contract_ids.append(result["contract"]["id"])
    team.employee_ids.append(result["employee_id"])
    api.remember_user(result["user_id"])

    login, _ = api.sso_login(pinfl, full_name=name)
    r = team.c.get("/api/v1/my/contracts", headers=login["headers"])
    assert r.status_code == 200, r.text
    assert [c["id"] for c in data(r)["items"]] == [result["contract"]["id"]]


# ---------- отчёт и слияние ----------


def test_duplicates_report_and_merge(api, team, role_ids):
    name = f"{surname()} Erkin"
    real = contractor(api, role_ids, name.upper(), phone="+998934914423")
    dup = contractor(api, role_ids, name, pinfl=near_pinfl(real["pinfl"]))
    contract = team.contract(contractor_id=dup["id"])
    r = team.c.post(
        "/api/v1/hr/employees",
        headers=api.superadmin,
        json={
            "kind": "FHSH",
            "full_name": name,
            "pinfl": dup["pinfl"],
            "user_id": dup["id"],
            "contract_id": contract["id"],
        },
    )
    assert r.status_code == 201, r.text
    card = data(r)
    team.employee_ids.append(card["id"])

    # Отчёт видит пару и карточку; не Super Admin — 403.
    assert team.c.get(f"{USERS}/duplicates", headers=team.reviewer).status_code == 403
    r = team.c.get(f"{USERS}/duplicates", headers=api.superadmin)
    assert r.status_code == 200, r.text
    pair = next(
        p for p in data(r)["pairs"] if {u["id"] for u in p["users"]} == {real["id"], dup["id"]}
    )
    assert pair["strong"]

    r = team.c.get(f"{USERS}/{real['id']}/similar", headers=api.superadmin)
    assert dup["id"] in [u["id"] for u in data(r)]

    # Предпросмотр ничего не меняет.
    r = team.c.post(
        f"{USERS}/{real['id']}/merge/preview",
        headers=api.superadmin,
        json={"source_id": dup["id"]},
    )
    assert r.status_code == 200, r.text
    preview = data(r)
    assert preview["blockers"] == []
    moved = {(t["table"], t["column"]): t["rows"] for t in preview["tables"]}
    assert moved[("contracts", "contractor_id")] == 1
    assert moved[("hr_employees", "user_id")] == 1
    assert (
        db_scalar(
            text("SELECT contractor_id FROM contracts WHERE id = :id"), {"id": contract["id"]}
        )
        == dup["id"]
    )

    r = team.c.post(
        f"{USERS}/{real['id']}/merge", headers=team.reviewer, json={"source_id": dup["id"]}
    )
    assert r.status_code == 403

    r = team.c.post(
        f"{USERS}/{real['id']}/merge", headers=api.superadmin, json={"source_id": dup["id"]}
    )
    assert r.status_code == 200, r.text
    merged = data(r)
    assert merged["keep"]["employee"]["id"] == card["id"]
    assert [c["id"] for c in merged["keep"]["contracts"]] == [contract["id"]]

    assert team.c.get(f"{USERS}/{dup['id']}", headers=api.superadmin).status_code == 404
    assert (
        db_scalar(
            text("SELECT contractor_id FROM contracts WHERE id = :id"), {"id": contract["id"]}
        )
        == real["id"]
    )
    row = db_run(
        lambda s: s.execute(
            text("SELECT user_id, pinfl FROM hr_employees WHERE id = :id"), {"id": card["id"]}
        )
    ).one()
    assert tuple(row) == (real["id"], real["pinfl"])

    login, _ = api.sso_login(real["pinfl"], full_name=name)
    r = team.c.get("/api/v1/my/contracts", headers=login["headers"])
    assert [c["id"] for c in data(r)["items"]] == [contract["id"]]

    r = team.c.get(f"{USERS}/{real['id']}/audit", headers=api.superadmin)
    assert r.status_code == 200, r.text
    actions = [a["action"] for a in data(r)]
    assert "MERGE" in actions and "CREATE" in actions
    r = team.c.get(f"{USERS}/{real['id']}/links", headers=api.superadmin)
    assert data(r)["employee"]["id"] == card["id"]


def test_merge_blocked_when_both_have_cards(api, team, role_ids):
    name = f"{surname()} Anvar"
    a = contractor(api, role_ids, name)
    b = contractor(api, role_ids, name)
    for user in (a, b):
        r = team.c.post(
            "/api/v1/hr/employees",
            headers=api.superadmin,
            json={"kind": "FHSH", "full_name": name, "pinfl": user["pinfl"], "user_id": user["id"]},
        )
        assert r.status_code == 201, r.text
        team.employee_ids.append(data(r)["id"])

    r = team.c.post(
        f"{USERS}/{a['id']}/merge/preview", headers=api.superadmin, json={"source_id": b["id"]}
    )
    assert "both_have_hr_cards" in data(r)["blockers"]
    r = team.c.post(f"{USERS}/{a['id']}/merge", headers=api.superadmin, json={"source_id": b["id"]})
    assert r.status_code == 409 and r.json()["code"] == "user_merge_blocked", r.text

    r = team.c.post(
        f"{USERS}/{a['id']}/merge/preview", headers=api.superadmin, json={"source_id": a["id"]}
    )
    assert data(r)["blockers"] == ["same_user"]


# ---------- смежные защиты ----------


def test_hr_contract_must_belong_to_card_account(api, team, role_ids):
    name = f"{surname()} Bobur"
    owner = contractor(api, role_ids, name)
    stranger = contractor(api, role_ids, f"{surname()} Other")
    contract = team.contract(contractor_id=owner["id"])

    r = team.c.post(
        "/api/v1/hr/employees",
        headers=api.superadmin,
        json={
            "kind": "FHSH",
            "full_name": name,
            "user_id": stranger["id"],
            "contract_id": contract["id"],
        },
    )
    assert r.status_code == 409 and r.json()["code"] == "hr_contract_owner_mismatch", r.text

    # Карточка без учётки получает учётку исполнителя по договору.
    r = team.c.post(
        "/api/v1/hr/employees",
        headers=api.superadmin,
        json={"kind": "FHSH", "full_name": name, "contract_id": contract["id"]},
    )
    assert r.status_code == 201, r.text
    card = data(r)
    team.employee_ids.append(card["id"])
    assert card["user_id"] == owner["id"]

    # Роль исполнителя с действующим договором не меняется без force.
    r = team.c.put(
        f"/api/v1/hr/employees/{card['id']}/role",
        headers=api.superadmin,
        json={"role_id": role_ids["HR_OPERATOR"]},
    )
    assert r.status_code == 409 and r.json()["code"] == "hr_role_active_contract", r.text
    r = team.c.put(
        f"/api/v1/hr/employees/{card['id']}/role",
        headers=api.superadmin,
        json={"role_id": role_ids["HR_OPERATOR"], "force": True},
    )
    assert r.status_code == 200, r.text


def test_contract_closes_with_blocked_contractor(api, team, role_ids):
    person = contractor(api, role_ids, f"{surname()} Jasur")
    contract = team.contract(contractor_id=person["id"])
    r = team.c.post(
        f"{USERS}/{person['id']}/status", headers=api.superadmin, json={"status": "BLOCKED"}
    )
    assert r.status_code == 200, r.text
    r = team.c.patch(
        f"{CONTRACTS}/{contract['id']}",
        headers=team.reviewer,
        json={
            "contractor_id": person["id"],
            "approver_id": team.approver_me["id"],
            "status": "CLOSED",
        },
    )
    assert r.status_code == 200, r.text
    assert data(r)["status"] == "CLOSED"


def test_sso_pinfl_collision_is_409_not_500(api, client, role_ids):
    taken = api.fresh_pinfl()
    staff = {"role_id": role_ids["HR_OPERATOR"]}
    assert api.create_user(pinfl=taken, full_name="TEST Taken", **staff).status_code == 201
    r = api.create_user(pinfl=None, password="password123", full_name="TEST No Pinfl", **staff)
    assert r.status_code == 201, r.text
    no_pinfl = data(r)
    sub = f"test-sub-{api.username()}"

    async def link(session):
        await session.execute(
            text("UPDATE users SET sso_sub = :s WHERE id = :id"), {"s": sub, "id": no_pinfl["id"]}
        )

    db_run(link)
    r = client.post(
        "/api/v1/auth/sso/mock-login", json={"pinfl": taken, "full_name": "TEST X", "sub": sub}
    )
    assert r.status_code == 409 and r.json()["code"] == "pinfl_already_exists", r.text


def test_user_audit_and_pinfl_checksum(api, role_ids):
    r = api.create_user(
        pinfl="51305010165200", full_name="TEST Typo", role_id=role_ids["HR_OPERATOR"]
    )
    assert r.status_code == 400 and r.json()["code"] == "pinfl_checksum", r.text

    r = api.create_user(role_id=role_ids["HR_OPERATOR"], full_name="TEST Audit")
    assert r.status_code == 201, r.text
    user = data(r)
    c = api.client
    r = c.patch(f"{USERS}/{user['id']}", headers=api.superadmin, json={"phone": "+998901112233"})
    assert r.status_code == 200, r.text
    r = c.post(
        f"{USERS}/{user['id']}/role",
        headers=api.superadmin,
        json={"role_id": role_ids["HR_MANAGER"]},
    )
    assert r.status_code == 200, r.text
    audit = data(c.get(f"{USERS}/{user['id']}/audit", headers=api.superadmin))
    by_action = {a["action"]: a for a in audit}
    assert set(by_action) == {"CREATE", "UPDATE", "ROLE"}
    assert by_action["UPDATE"]["details"]["fields"] == ["phone"]
    assert by_action["ROLE"]["details"] == {"old": "HR_OPERATOR", "new": "HR_MANAGER"}

    # Список пользователей отдаёт ПИНФЛ (поиск по нему уже работал).
    r = c.get(USERS, headers=api.superadmin, params={"search": user["pinfl"]})
    assert [u["pinfl"] for u in data(r)["items"]] == [user["pinfl"]]


def test_merge_skips_tables_missing_in_db(api, team, role_ids):
    """Схема БД может отставать от моделей (в проде не было act_signing_settings)."""
    from sqlalchemy import Column, ForeignKey, Integer, Table

    from src.database import Base

    ghost = Table(
        "test_ghost_table_not_in_db",
        Base.metadata,
        Column("id", Integer, primary_key=True),
        Column("user_id", Integer, ForeignKey("users.id")),
    )
    try:
        name = f"{surname()} Ghost"
        a = contractor(api, role_ids, name)
        b = contractor(api, role_ids, name)
        r = team.c.post(
            f"{USERS}/{a['id']}/merge/preview", headers=api.superadmin, json={"source_id": b["id"]}
        )
        assert r.status_code == 200, r.text
        assert "test_ghost_table_not_in_db" not in [t["table"] for t in data(r)["tables"]]
        r = team.c.post(
            f"{USERS}/{a['id']}/merge", headers=api.superadmin, json={"source_id": b["id"]}
        )
        assert r.status_code == 200, r.text
    finally:
        Base.metadata.remove(ghost)
