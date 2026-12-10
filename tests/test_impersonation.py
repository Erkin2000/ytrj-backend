"""Вход Super Admin под пользователем: кто может, под кем, ограничения, обновление, выход, журнал."""

import pytest
from sqlalchemy import text

from tests.conftest import bearer, data, db_run

AUTH = "/api/v1/auth"


@pytest.fixture
def staff(api, role_ids):
    """Сотрудник маркетинга и второй сотрудник; журнал их сессий чистим после теста."""
    worker, worker_me = api.staff(role_id=role_ids["MARKETING"], full_name="TEST Ishchi")
    other, other_me = api.staff(role_id=role_ids["MARKETING"], full_name="TEST Boshqa")
    ids = [worker_me["id"], other_me["id"]]
    yield {"worker": (worker, worker_me), "other": (other, other_me)}

    async def run(session):
        await session.execute(
            text("DELETE FROM impersonation_sessions WHERE target_id = ANY(:ids)"), {"ids": ids}
        )

    db_run(run)


def impersonate(client, headers, user_id, **body):
    return client.post(f"{AUTH}/impersonate", headers=headers, json={"user_id": user_id, **body})


def test_only_superuser_and_valid_targets(client, superadmin, api, staff):
    worker, worker_me = staff["worker"]
    _, other_me = staff["other"]

    # Обычный сотрудник не может входить под другими.
    r = impersonate(client, worker, other_me["id"])
    assert r.status_code == 403

    admin_me = data(client.get(f"{AUTH}/me", headers=superadmin))
    login, applicant_me = api.sso_login(full_name="TEST Applicant")
    for target in (admin_me["id"], applicant_me["id"], 999_999_999):
        r = impersonate(client, superadmin, target)
        assert r.status_code == 400 and r.json()["code"] == "impersonation_target", target

    # Заблокированный — тоже нельзя.
    r = client.post(
        f"/api/v1/users/{other_me['id']}/status", headers=superadmin, json={"status": "BLOCKED"}
    )
    assert r.status_code == 200, r.text
    r = impersonate(client, superadmin, other_me["id"])
    assert r.status_code == 400 and r.json()["code"] == "impersonation_target"


def test_impersonation_session(client, superadmin, staff):
    _, worker_me = staff["worker"]
    r = impersonate(client, superadmin, worker_me["id"], reason="Vazifalarni tekshirish")
    assert r.status_code == 200, r.text
    tokens = data(r)
    assert 0 < tokens["expires_in"] <= 3600
    as_worker = bearer(tokens["access_token"])

    me = data(client.get(f"{AUTH}/me", headers=as_worker))
    assert me["id"] == worker_me["id"] and me["is_superuser"] is False
    assert me["permissions"] == worker_me["permissions"]
    assert me["impersonation"]["admin_name"] and me["impersonation"]["expires_at"]
    # Обычный вход сотрудника — без пометки.
    assert data(client.get(f"{AUTH}/me", headers=superadmin))["impersonation"] is None

    # Под пользователем — без пароля, «выйти везде» и вложенного входа.
    r = client.post(
        f"{AUTH}/change-password",
        headers=as_worker,
        json={"current_password": "x", "new_password": "Newpass123!"},
    )
    assert r.status_code == 403 and r.json()["code"] == "impersonation_forbidden"
    r = client.post(f"{AUTH}/logout-all", headers=as_worker)
    assert r.status_code == 403 and r.json()["code"] == "impersonation_forbidden"
    assert impersonate(client, as_worker, worker_me["id"]).status_code == 403
    assert client.get(f"{AUTH}/impersonations", headers=as_worker).status_code == 403

    # Refresh даёт новую пару той же сессии.
    r = client.post(f"{AUTH}/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert r.status_code == 200, r.text
    renewed = data(r)
    as_worker = bearer(renewed["access_token"])
    assert data(client.get(f"{AUTH}/me", headers=as_worker))["impersonation"] is not None

    # Журнал видит активную сессию с причиной.
    journal = data(
        client.get(
            f"{AUTH}/impersonations", headers=superadmin, params={"user_id": worker_me["id"]}
        )
    )
    entry = journal[0]
    assert entry["target_id"] == worker_me["id"] and entry["active"] is True
    assert entry["reason"] == "Vazifalarni tekshirish" and entry["ended_at"] is None

    # Выход: токены сессии сразу недействительны, журнал закрыт, Super Admin — как был.
    assert client.post(f"{AUTH}/impersonate/stop", headers=as_worker).status_code == 200
    r = client.get(f"{AUTH}/me", headers=as_worker)
    assert r.status_code == 401 and r.json()["code"] == "impersonation_ended"
    r = client.post(f"{AUTH}/refresh", json={"refresh_token": renewed["refresh_token"]})
    assert r.status_code == 401
    entry = data(
        client.get(
            f"{AUTH}/impersonations", headers=superadmin, params={"user_id": worker_me["id"]}
        )
    )[0]
    assert entry["active"] is False and entry["ended_at"] is not None
    assert client.get(f"{AUTH}/me", headers=superadmin).status_code == 200
    # «Выйти» без входа под пользователем — ошибка.
    r = client.post(f"{AUTH}/impersonate/stop", headers=superadmin)
    assert r.status_code == 400 and r.json()["code"] == "not_impersonating"


def test_impersonation_expires(client, superadmin, staff):
    _, worker_me = staff["worker"]
    tokens = data(impersonate(client, superadmin, worker_me["id"]))
    as_worker = bearer(tokens["access_token"])
    assert client.get(f"{AUTH}/me", headers=as_worker).status_code == 200

    async def expire(session):
        await session.execute(
            text(
                "UPDATE impersonation_sessions SET expires_at = now() - interval '1 minute' "
                "WHERE target_id = :u"
            ),
            {"u": worker_me["id"]},
        )

    db_run(expire)
    r = client.get(f"{AUTH}/me", headers=as_worker)
    assert r.status_code == 401 and r.json()["code"] == "impersonation_ended"
    r = client.post(f"{AUTH}/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert r.status_code == 401
