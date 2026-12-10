"""PASSWORD_ONLY_MODE (стенд кибербезопасности): вход всех ролей по логину и паролю,
подпись бюллетеня паролем вместо ключа E-IMZO."""

import importlib.util
from pathlib import Path

import pytest
from sqlalchemy import text

from src.account.models.user_model import UserORM
from src.auth.services.password_service import hash_password
from src.auth.services.signer_service import PASSWORD_SERIAL, confirm_signer
from src.common.responses.exceptions import (
    EimzoSignerMismatchException,
    InvalidSignPasswordException,
    SignCodeRequiredException,
    SignPasswordRequiredException,
)
from src.config import settings
from tests.conftest import data, db_run
from tests.test_acts import FUND, SETTINGS, team  # noqa: F401
from tests.test_bulletins import council_list, fund, pdf_upload  # noqa: F401

PASSWORD = "Cyber-Test-12345"

_MIGRATION = Path(__file__).parents[1] / "src/alembic/versions/2026_12_10_cyber_test_users.py"
_spec = importlib.util.spec_from_file_location("cyber_test_users", _MIGRATION)
seed = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(seed)


@pytest.fixture
def password_mode(monkeypatch):
    monkeypatch.setattr(settings, "PASSWORD_ONLY_MODE", True)


def login(api, username, password=PASSWORD):
    return api.client.post("/api/v1/auth/login", json={"username": username, "password": password})


def password_user(api, role_id, pinfl=None):
    r = api.create_user(password=PASSWORD, role_id=role_id, pinfl=pinfl or api.fresh_pinfl())
    assert r.status_code == 201, r.text
    return data(r)


# ---------- confirm_signer ----------


def person(pinfl="88888000000099"):
    return UserORM(username="x", pinfl=pinfl, full_name="X", hashed_password=hash_password(PASSWORD))


async def test_confirm_signer_password_mode(password_mode):
    certificate = await confirm_signer(person(), code=None, password=PASSWORD)
    assert certificate.pinfl == "88888000000099" and certificate.serial_number == PASSWORD_SERIAL

    with pytest.raises(SignPasswordRequiredException):
        await confirm_signer(person(), code="mock-88888000000099", password=None)
    with pytest.raises(InvalidSignPasswordException):
        await confirm_signer(person(), code=None, password="wrong")
    with pytest.raises(EimzoSignerMismatchException):
        await confirm_signer(person(pinfl=None), code=None, password=PASSWORD)


async def test_confirm_signer_eimzo_mode():
    assert settings.PASSWORD_ONLY_MODE is False
    with pytest.raises(SignCodeRequiredException):
        await confirm_signer(person(), code=None, password=PASSWORD)


# ---------- вход ----------


def test_password_login_closed_for_council_and_applicant_by_default(api):
    for username in ("qa_council_member", "qa_applicant"):
        r = login(api, username, seed.TEST_USERS[username][2])
        assert r.status_code == 403, (username, r.text)


def test_seeded_users_of_all_roles_log_in_with_password(api, role_ids, password_mode):
    """Миграция заводит по пользователю на каждую роль; все входят по паролю."""
    assert {role for role, *_ in seed.TEST_USERS.values()} == set(role_ids)
    for username, (role, _, password, _) in seed.TEST_USERS.items():
        r = login(api, username, password)
        assert r.status_code == 200, (username, r.text)
        me = data(api.client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {data(r)['access_token']}"}))
        assert me["role"]["code"] == role

    config = data(api.client.get("/api/v1/auth/eimzo/config"))
    assert config["password_only"] is True


# ---------- подпись бюллетеня паролем ----------


def test_council_member_signs_bulletin_with_password(api, role_ids, fund, password_mode):  # noqa: F811
    c = api.client
    member = password_user(api, role_ids["COUNCIL_MEMBER"])
    headers = {"Authorization": f"Bearer {data(login(api, member['username']))['access_token']}"}

    bid = api.bulletin(fund, name="TEST password sign", file=pdf_upload())["id"]
    assert bid in {b["id"] for b in council_list(api, headers, "to_sign")}
    c.get(f"/api/v1/council/bulletins/{bid}", headers=headers)
    c.get(f"/api/v1/council/bulletins/{bid}/file", headers=headers)

    sign = f"/api/v1/council/bulletins/{bid}/sign"
    r = c.post(sign, headers=headers, json={"decision": "AGREE", "code": f"mock-{member['pinfl']}"})
    assert r.status_code == 400 and r.json()["code"] == "sign_password_required", r.text
    r = c.post(sign, headers=headers, json={"decision": "AGREE", "password": "wrong"})
    assert r.status_code == 403 and r.json()["code"] == "invalid_sign_password", r.text

    r = c.post(sign, headers=headers, json={"decision": "AGREE", "password": PASSWORD})
    assert r.status_code == 200, r.text
    assert data(r)["my"]["status"] == "SIGNED"


# ---------- подпись акта паролем (способ подписи руководителя — E-IMZO) ----------


def test_approver_signs_act_with_password(api, team, password_mode):  # noqa: F811
    c = team.c
    hashed = hash_password(PASSWORD)

    async def set_password(session):
        await session.execute(
            text("UPDATE users SET hashed_password = :h WHERE id = :id"),
            {"h": hashed, "id": team.approver_me["id"]},
        )

    db_run(set_password)
    body = data(c.get(SETTINGS, headers=api.superadmin))
    body.pop("updated_at"), body.pop("updated_by")
    try:
        c.put(SETTINGS, headers=api.superadmin, json={**body, "approver_method": "EIMZO"})
        contract = team.contract()
        act = team.ready_draft(contract["id"], period=("2026-12-01", "2026-12-20"))
        team.submit(act["id"])  # исполнитель — подпись от руки
        assert c.post(f"{FUND}/{act['id']}/accept", headers=team.reviewer).status_code == 200

        sign = f"{FUND}/{act['id']}/sign"
        r = c.post(sign, headers=team.approver, json={"password": "wrong"})
        assert r.status_code == 403 and r.json()["code"] == "invalid_sign_password", r.text
        r = c.post(sign, headers=team.approver, json={"password": PASSWORD})
        assert r.status_code == 200, r.text
        approver = next(s for s in data(r)["signatures"] if s["role"] == "APPROVER")
        assert approver["cert_serial_number"] == PASSWORD_SERIAL
    finally:
        c.delete(SETTINGS, headers=api.superadmin)
