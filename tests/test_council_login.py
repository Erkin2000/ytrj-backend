"""Способ входа члена Совета: ключ E-IMZO или логин и пароль (выбирает Super Admin)."""

import pytest
from sqlalchemy import select, text

from src.account.models.user_model import CouncilLoginMethod, UserORM
from tests.conftest import bearer, data, db_all, db_run
from tests.test_admin_panel import admin_client, role_pk  # noqa: F401

PASSWORD = "Council12345"


def login(api, username, password=PASSWORD):
    return api.client.post("/api/v1/auth/login", json={"username": username, "password": password})


def eimzo(api, pinfl):
    return api.client.post("/api/v1/auth/eimzo/login", json={"code": f"mock-{pinfl}"})


def patch(api, user_id, headers=None, **body):
    return api.client.patch(
        f"/api/v1/users/{user_id}", headers=headers or api.superadmin, json=body
    )


@pytest.fixture
def council_role(role_ids):
    return role_ids["COUNCIL_MEMBER"]


def test_password_member_signs_in_with_password_only(api, council_role):
    pinfl = api.fresh_pinfl()
    r = api.create_user(
        pinfl=pinfl, password=PASSWORD, role_id=council_role, council_login_method="PASSWORD"
    )
    assert r.status_code == 201, r.text
    user = data(r)
    assert user["council_login_method"] == "PASSWORD"

    r = login(api, user["username"])
    assert r.status_code == 200, r.text
    me = data(api.client.get("/api/v1/auth/me", headers=bearer(data(r)["access_token"])))
    assert me["role"]["code"] == "COUNCIL_MEMBER"

    assert login(api, user["username"], "wrong-password").status_code == 401
    r = eimzo(api, pinfl)
    assert r.status_code == 403 and r.json()["code"] == "council_login_via_password"
    r = api.client.post("/api/v1/auth/sso/mock-login", json={"pinfl": pinfl, "full_name": "TEST"})
    assert r.status_code == 403 and r.json()["code"] == "council_login_via_password"


def test_password_member_without_pinfl(api, council_role):
    r = api.create_user(
        pinfl=None, password=PASSWORD, role_id=council_role, council_login_method="PASSWORD"
    )
    assert r.status_code == 201, r.text
    assert login(api, data(r)["username"]).status_code == 200


def test_credentials_must_match_method(api, council_role, role_ids):
    r = api.create_user(role_id=council_role, council_login_method="PASSWORD")
    assert r.status_code == 400 and r.json()["code"] == "council_password_required"
    r = api.create_user(pinfl=None, password=PASSWORD, role_id=council_role)
    assert r.status_code == 400 and r.json()["code"] == "council_pinfl_required"
    r = api.create_user(
        password=PASSWORD, role_id=role_ids["FUND_OPERATOR"], council_login_method="PASSWORD"
    )
    assert r.status_code == 400 and r.json()["code"] == "council_login_method_role"


def test_switching_method_closes_sessions(api, council_role):
    pinfl = api.fresh_pinfl()
    user = data(api.create_user(pinfl=pinfl, role_id=council_role))
    assert user["council_login_method"] == "EIMZO"
    refresh = data(eimzo(api, pinfl))["refresh_token"]

    r = patch(api, user["id"], council_login_method="PASSWORD")
    assert r.status_code == 400 and r.json()["code"] == "council_password_required"
    r = patch(api, user["id"], council_login_method="PASSWORD", password=PASSWORD)
    assert r.status_code == 200, r.text
    r = api.client.post("/api/v1/auth/refresh", json={"refresh_token": refresh})
    assert r.status_code >= 400
    assert login(api, user["username"]).status_code == 200

    r = patch(api, user["id"], full_name="TEST Council")
    assert data(r)["council_login_method"] == "PASSWORD"

    assert patch(api, user["id"], council_login_method="EIMZO").status_code == 200
    assert login(api, user["username"]).json()["code"] == "council_login_via_eimzo"
    assert eimzo(api, pinfl).status_code == 200


def test_method_is_reset_with_role(api, council_role, role_ids):
    user = data(
        api.create_user(password=PASSWORD, role_id=council_role, council_login_method="PASSWORD")
    )
    url = f"/api/v1/users/{user['id']}/role"
    for role_id, method in ((role_ids["FUND_OPERATOR"], None), (council_role, "EIMZO")):
        r = api.client.post(url, headers=api.superadmin, json={"role_id": role_id})
        assert r.status_code == 200, r.text
        assert data(r)["council_login_method"] == method


def test_direction_admin_cannot_choose_method(api, council_role):
    headers, _ = api.staff(eimzo=True, role_id=council_role, is_direction_admin=True)
    r = api.create_user(headers, password=PASSWORD, council_login_method="PASSWORD")
    assert r.status_code == 403 and r.json()["code"] == "council_login_method_forbidden"

    r = api.create_user(headers)
    assert r.status_code == 201, r.text
    r = patch(api, data(r)["id"], headers, password=PASSWORD, council_login_method="PASSWORD")
    assert r.status_code == 403 and r.json()["code"] == "council_login_method_forbidden"


# ---------- голосование без ЭЦП ----------


@pytest.fixture
def fund(api, role_ids):
    return api.staff(role_id=role_ids["FUND_OPERATOR"])[0]


@pytest.fixture
def voter(api, council_role):
    """Член Совета со входом по паролю и без ПИНФЛ: (headers, id)."""
    user = data(
        api.create_user(
            pinfl=None,
            password=PASSWORD,
            role_id=council_role,
            council_login_method="PASSWORD",
            full_name="TEST Parol",
        )
    )
    return bearer(data(login(api, user["username"]))["access_token"]), user["id"]


def vote(api, headers, bulletin_id, **body):
    api.client.get(f"/api/v1/council/bulletins/{bulletin_id}", headers=headers)
    return api.client.post(
        f"/api/v1/council/bulletins/{bulletin_id}/sign",
        headers=headers,
        json={"decision": "AGREE", **body},
    )


def test_password_member_votes_without_key(api, fund, voter, council_role, admin_client):  # noqa: F811
    key_headers, key_me = api.staff(eimzo=True, role_id=council_role, full_name="TEST Kalit")
    headers, user_id = voter
    bid = api.bulletin(fund)["id"]

    # Не открыв бюллетень, проголосовать нельзя и без ЭЦП.
    url = f"/api/v1/council/bulletins/{bid}"
    r = api.client.post(f"{url}/sign", headers=headers, json={"decision": "AGREE"})
    assert r.status_code == 400 and r.json()["code"] == "bulletin_not_viewed"
    assert data(api.client.get(url, headers=headers))["my"]["sign_method"] == "PASSWORD"

    r = vote(api, headers, bid)
    assert r.status_code == 200, r.text
    mine = data(r)["my"]
    assert mine["decision"] == "AGREE" and mine["sign_method"] == "PASSWORD"
    assert mine["certificate"] is None
    assert vote(api, headers, bid).json()["code"] == "bulletin_already_signed"

    # Член Совета с ключом без code подписать не может.
    r = vote(api, key_headers, bid)
    assert r.status_code == 400 and r.json()["code"] == "eimzo_invalid_code"
    assert api.sign(key_headers, bid, key_me["pinfl"]).status_code == 200

    detail = data(api.client.get(f"/api/v1/fund/bulletins/{bid}", headers=fund))
    rows = {s["member"]["id"]: s for s in detail["signature_list"] if s["member"]}
    assert rows[user_id]["sign_method"] == "PASSWORD"
    assert rows[user_id]["certificate"] is None and len(rows[user_id]["document_hash"]) == 64
    assert rows[key_me["id"]]["sign_method"] == "EIMZO" and rows[key_me["id"]]["certificate"]

    pdf = api.client.get(f"/api/v1/fund/bulletins/{bid}/pdf", headers=fund)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert "Без ЭЦП" in admin_client.get(f"/admin/bulletin-orm/details/{bid}?lang=ru").text
    page = admin_client.get(f"/admin/bulletin-signature-orm/details/{rows[user_id]['id']}?lang=ru")
    assert page.status_code == 200 and "Без ЭЦП" in page.text


def test_super_admin_cannot_vote_for_password_member(api, fund, voter):
    _, user_id = voter
    bid = api.bulletin(fund)["id"]
    r = api.client.post(
        "/api/v1/auth/impersonate", headers=api.superadmin, json={"user_id": user_id}
    )
    assert r.status_code == 200, r.text
    try:
        r = vote(api, bearer(data(r)["access_token"]), bid)
        assert r.status_code == 403 and r.json()["code"] == "impersonation_forbidden"
    finally:

        async def cleanup(session):
            await session.execute(
                text("DELETE FROM impersonation_sessions WHERE target_id = :id"), {"id": user_id}
            )

        db_run(cleanup)


def test_direction_admin_cannot_change_voter_password(api, voter, council_role):
    headers, _ = api.staff(eimzo=True, role_id=council_role, is_direction_admin=True)
    r = patch(api, voter[1], headers, password="Another12345")
    assert r.status_code == 403 and r.json()["code"] == "council_password_change_forbidden"
    assert patch(api, voter[1], headers, full_name="TEST Yangi").status_code == 200
    assert patch(api, voter[1], password="Another12345").status_code == 200


def test_admin_panel_form(api, admin_client, role_pk):  # noqa: F811
    assert 'name="council_login_method"' in admin_client.get("/admin/user-orm/create").text
    council = str(role_pk["COUNCIL_MEMBER"])

    def save(path, **fields):
        return admin_client.post(
            f"/admin/user-orm/{path}",
            data={"status": "ACTIVE", "role": council, **fields},
            follow_redirects=False,
        )

    username, pinfl = api.username(), api.fresh_pinfl()
    r = save("create", username=username, pinfl=pinfl, council_login_method="PASSWORD")
    assert r.status_code == 400
    r = save("create", username=username, pinfl=pinfl, password=PASSWORD)
    assert r.status_code == 400  # по умолчанию ключ ЭЦП — пароль не задаётся
    r = save("create", username=username)
    assert r.status_code == 400  # ключ ЭЦП без ПИНФЛ

    r = save(
        "create",
        username=username,
        pinfl=pinfl,
        password=PASSWORD,
        council_login_method="PASSWORD",
    )
    assert r.status_code in (302, 303), r.text[:300]
    ((user_id, method),) = db_all(
        select(UserORM.id, UserORM.council_login_method).where(UserORM.username == username)
    )
    api.remember_user(user_id)
    assert method == CouncilLoginMethod.PASSWORD
    assert login(api, username).status_code == 200

    page = admin_client.get(f"/admin/user-orm/edit/{user_id}").text
    assert 'selected value="PASSWORD"' in page
    assert admin_client.get(f"/admin/user-orm/details/{user_id}").status_code == 200

    r = save(f"edit/{user_id}", username=username, pinfl=pinfl, council_login_method="EIMZO")
    assert r.status_code in (302, 303), r.text[:300]
    assert login(api, username).json()["code"] == "council_login_via_eimzo"
    assert eimzo(api, pinfl).status_code == 200
