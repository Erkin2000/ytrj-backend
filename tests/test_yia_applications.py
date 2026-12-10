"""Интеграция заявок с YIA Portal: list, файлы, триггеры БД, надгробия, очередь push (с БД)."""

import asyncio
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import text

from src.config import settings
from src.yia import auth as yia_auth
from src.yia import push
from src.yia.auth import generate_key, hash_key
from tests.conftest import _Session, data, db_all, db_run, db_scalar

LIST = "/api/v1/yia/applications"
# Метки времени тестовых заявок — в будущем, чтобы updated_from отсекал остальные данные БД.
BASE = datetime(2099, 1, 1, tzinfo=UTC)


@pytest.fixture
def key(client):
    """Ключ портала: в БД только хэш. Удаляется после теста."""
    value = generate_key()

    async def create(session):
        return await session.scalar(
            text(
                "INSERT INTO yia_api_keys (name, key_prefix, key_hash) "
                "VALUES ('TEST', :prefix, :hash) RETURNING id"
            ),
            {"prefix": value[:12], "hash": hash_key(value)},
        )

    key_id = db_run(create)
    yield {"Authorization": f"Bearer {value}"}
    db_run(lambda s: s.execute(text("DELETE FROM yia_api_keys WHERE id = :id"), {"id": key_id}))


@pytest.fixture
def ip_allowed(monkeypatch):
    # TestClient приходит с адреса "testclient" (не IP): пропускаем проверку IP.
    monkeypatch.setattr(yia_auth, "client_ip_allowed", lambda host: True)
    yia_auth.rate_limiter._hits.clear()


@pytest.fixture
def product_and_bank(api, role_ids, banks):
    bank = next(
        (
            b
            for b in banks
            if b.get("is_active", True)
            and "SELF_EMPLOYED" in (b.get("allowed_subject_types") or [])
        ),
        None,
    )
    if bank is None:
        pytest.skip("Нет активного банка для SELF_EMPLOYED")
    fund, _ = api.staff(role_id=role_ids["FUND_OPERATOR"])
    return api.product(fund, [bank["id"]]), bank


def new_draft(api, applicant, product, bank) -> int:
    r = api.client.post(
        "/api/v1/applications",
        headers=applicant,
        json={"product_id": product["id"], "subject_type": "SELF_EMPLOYED", "bank_id": bank["id"]},
    )
    assert r.status_code == 201, r.text
    app_id = data(r)["id"]
    api.application_ids.append(app_id)
    return app_id


def updated_at(app_id: int) -> datetime:
    return db_scalar(text("SELECT updated_at FROM applications WHERE id = :id"), {"id": app_id})


def set_updated_at(ids_to_ts: dict[int, datetime]) -> None:
    async def run(session):
        for app_id, ts in ids_to_ts.items():
            await session.execute(
                text("UPDATE applications SET updated_at = :ts WHERE id = :id"),
                {"ts": ts, "id": app_id},
            )

    db_run(run)


def queue_row(app_id: int):
    rows = db_all(
        text(
            "SELECT version, attempts, failed_at, last_http_status, locked_until "
            "FROM yia_application_push_queue WHERE application_id = :id"
        ),
        {"id": app_id},
    )
    return rows[0] if rows else None


def cleanup_yia(ids: list[int]) -> None:
    async def run(session):
        for table in ("yia_application_tombstones", "yia_application_push_queue"):
            await session.execute(
                text(f"DELETE FROM {table} WHERE application_id = ANY(:ids)"), {"ids": ids}
            )

    db_run(run)


# ---------- auth ----------


def test_list_auth(client, key, monkeypatch):
    monkeypatch.setattr(settings, "YIA_LIST_ALLOWED_IPS", "10.0.0.0/8")
    # Адрес не из списка — 403 даже с верным ключом.
    r = client.get(LIST, headers=key)
    assert r.status_code == 403 and r.json()["error"]["code"] == "ip_not_allowed"
    assert r.headers["X-Request-ID"]

    # IP берётся из X-Real-IP (его ставит nginx), а не из подделываемого X-Forwarded-For.
    r = client.get(LIST, headers={**key, "X-Forwarded-For": "10.1.2.3"})
    assert r.status_code == 403
    r = client.get(LIST, headers={**key, "X-Real-IP": "10.1.2.3"})
    assert r.status_code == 200
    r = client.get(
        LIST, headers={**key, "X-Real-IP": "203.0.113.5", "X-Forwarded-For": "10.1.2.3"}
    )
    assert r.status_code == 403

    monkeypatch.setattr(yia_auth, "client_ip_allowed", lambda host: True)
    yia_auth.rate_limiter._hits.clear()
    for headers in ({}, {"Authorization": "Bearer wrong"}, {"Authorization": "Basic abc"}):
        r = client.get(LIST, headers=headers)
        assert r.status_code == 401, headers
        assert r.json()["error"]["code"] == "invalid_token"
    # Ключ в query не принимается.
    token = key["Authorization"].split()[1]
    assert client.get(f"{LIST}?key={token}").status_code == 401

    r = client.get(f"{LIST}?limit=1", headers=key)
    assert r.status_code == 200, r.text
    assert set(r.json()) == {"items", "next_cursor"}

    # Ротация: просроченный ключ больше не работает.
    db_run(
        lambda s: s.execute(
            text(
                "UPDATE yia_api_keys SET expires_at = now() - interval '1 second' "
                "WHERE key_hash = :h"
            ),
            {"h": hash_key(token)},
        )
    )
    assert client.get(LIST, headers=key).status_code == 401


def test_list_rate_limit(client, key, ip_allowed, monkeypatch):
    monkeypatch.setattr(settings, "YIA_LIST_RATE_LIMIT_PER_MINUTE", 2)
    assert client.get(f"{LIST}?limit=1", headers=key).status_code == 200
    assert client.get(f"{LIST}?limit=1", headers=key).status_code == 200
    r = client.get(f"{LIST}?limit=1", headers=key)
    assert r.status_code == 429 and int(r.headers["Retry-After"]) >= 1


@pytest.mark.parametrize(
    "query",
    ["limit=0", "limit=501", "limit=x", "cursor=not-a-cursor", "updated_from=yesterday"],
)
def test_list_bad_params_are_400(client, key, ip_allowed, query):
    r = client.get(f"{LIST}?{query}", headers=key)
    assert r.status_code == 400, r.text
    assert r.json()["success"] is False and r.json()["error"]["code"]


# ---------- keyset ----------


def test_keyset_pages_have_no_gaps_or_duplicates(api, applicant, product_and_bank, key, ip_allowed):
    product, bank = product_and_bank
    ids = [new_draft(api, applicant, product, bank) for _ in range(5)]
    tomb_id = 2_000_000_000 + ids[0]
    same = BASE + timedelta(seconds=2, microseconds=123456)
    # Три заявки и надгробие с одинаковым updated_at — на границе страниц.
    stamps = {
        ids[0]: BASE + timedelta(seconds=1),
        ids[1]: same,
        ids[2]: same,
        ids[3]: same,
        ids[4]: BASE + timedelta(seconds=3),
    }
    set_updated_at(stamps)
    db_run(
        lambda s: s.execute(
            text(
                "INSERT INTO yia_application_tombstones (application_id, updated_at, payload) "
                "VALUES (:id, :ts, CAST(:payload AS jsonb))"
            ),
            {"id": tomb_id, "ts": same, "payload": f'{{"id": "{tomb_id}", "is_deleted": true}}'},
        )
    )
    try:
        assert updated_at(ids[1]) == same  # явное значение не перезаписывается триггером
        expected = sorted(
            [(ts, i) for i, ts in stamps.items()] + [(same, tomb_id)], key=lambda x: x
        )

        seen, sizes = [], []
        url = f"{LIST}?limit=2&updated_from={BASE.isoformat().replace('+', '%2B')}"
        while url:
            r = api.client.get(url, headers=key)
            assert r.status_code == 200, r.text
            body = r.json()
            sizes.append(len(body["items"]))
            seen.extend(int(item["id"]) for item in body["items"])
            url = f"{LIST}?limit=2&cursor={body['next_cursor']}" if body["next_cursor"] else None

        assert seen == [i for _, i in expected]
        assert sizes == [2, 2, 2]

        # Тот же порядок одной страницей; updated_at отдаётся с микросекундами.
        body = api.client.get(
            f"{LIST}?limit=500&updated_from=2099-01-01T05:00:00%2B05:00", headers=key
        ).json()
        assert [int(i["id"]) for i in body["items"]] == seen and body["next_cursor"] is None
        assert body["items"][1]["updated_at"] == "2099-01-01T05:00:02.123456+05:00"
    finally:
        cleanup_yia(ids + [tomb_id])


def test_change_during_paging_moves_item_to_the_end(
    api, applicant, product_and_bank, key, ip_allowed
):
    product, bank = product_and_bank
    ids = [new_draft(api, applicant, product, bank) for _ in range(3)]
    set_updated_at({app_id: BASE + timedelta(seconds=n) for n, app_id in enumerate(ids)})
    try:
        first = api.client.get(
            f"{LIST}?limit=1&updated_from=2099-01-01T00:00:00Z", headers=key
        ).json()
        assert [int(i["id"]) for i in first["items"]] == [ids[0]]
        # Пока идёт выгрузка, заявка с первой страницы изменилась.
        set_updated_at({ids[0]: BASE + timedelta(seconds=10)})
        rest = []
        cursor = first["next_cursor"]
        while cursor:
            body = api.client.get(f"{LIST}?limit=1&cursor={cursor}", headers=key).json()
            rest.extend(int(i["id"]) for i in body["items"])
            cursor = body["next_cursor"]
        assert rest == [ids[1], ids[2], ids[0]]
    finally:
        cleanup_yia(ids)


# ---------- триггеры, удаление, файлы ----------


def test_child_change_bumps_updated_at_and_enqueues(api, applicant, product_and_bank):
    product, bank = product_and_bank
    app_id = new_draft(api, applicant, product, bank)
    try:
        before = updated_at(app_id)
        version = queue_row(app_id)[0]
        stage = product["stages"][0]
        number = stage["fields"][0]
        r = api.client.put(
            f"/api/v1/applications/{app_id}/stages/{stage['id']}",
            headers=applicant,
            json={"values": {str(number["id"]): "1000"}},
        )
        assert r.status_code == 200, r.text
        assert updated_at(app_id) > before
        assert queue_row(app_id)[0] > version

        # Изменение профиля заявителя — тоже изменение заявки.
        before = updated_at(app_id)
        r = api.client.patch("/api/v1/auth/me", headers=applicant, json={"phone": "+998907654321"})
        assert r.status_code == 200, r.text
        assert updated_at(app_id) > before
    finally:
        cleanup_yia([app_id])


def test_deleted_draft_stays_in_list_as_tombstone(
    api, applicant, product_and_bank, key, ip_allowed
):
    product, bank = product_and_bank
    app_id = new_draft(api, applicant, product, bank)
    try:
        started = datetime.now(UTC) - timedelta(seconds=1)
        r = api.client.delete(f"/api/v1/applications/{app_id}", headers=applicant)
        assert r.status_code in (200, 204), r.text
        assert (
            db_scalar(text("SELECT count(*) FROM applications WHERE id = :id"), {"id": app_id}) == 0
        )

        body = api.client.get(
            f"{LIST}?limit=500&updated_from={started.isoformat().replace('+', '%2B')}",
            headers=key,
        ).json()
        [item] = [i for i in body["items"] if i["id"] == str(app_id)]
        assert item["is_deleted"] is True and item["attachments"] == []
        assert item["status"]["code"] == "draft" and item["applicant"]["pinfl"]
        # Удаление ставится в очередь push.
        assert queue_row(app_id) is not None
    finally:
        cleanup_yia([app_id])


def test_attachment_download(api, applicant, product_and_bank, key, ip_allowed, photo_upload):
    product, bank = product_and_bank
    app_id = new_draft(api, applicant, product, bank)
    photo = product["stages"][0]["fields"][1]
    r = api.client.post(
        f"/api/v1/applications/{app_id}/fields/{photo['id']}/files",
        headers=applicant,
        files=photo_upload("diplom.png"),
    )
    assert r.status_code == 201, r.text
    try:
        stamp = datetime.now(UTC) - timedelta(minutes=5)
        body = api.client.get(
            f"{LIST}?limit=500&updated_from={stamp.isoformat().replace('+', '%2B')}", headers=key
        ).json()
        [item] = [i for i in body["items"] if i["id"] == str(app_id)]
        [attachment] = item["attachments"]
        assert attachment["name"] == "diplom.png" and attachment["mime_type"] == "image/png"
        path = attachment["url"].split(settings.YIA_PUBLIC_BASE_URL.rstrip("/"), 1)[1]

        r = api.client.get(path, headers=key)
        assert r.status_code == 200 and r.content.startswith(b"\x89PNG")
        assert len(r.content) == attachment["size"]
        assert api.client.get(path).status_code == 401
        # Файл чужой заявки по этому адресу не отдаётся.
        other = path.replace(f"/applications/{app_id}/", f"/applications/{app_id + 1}/")
        assert api.client.get(other, headers=key).status_code == 404
        assert api.client.get(f"{LIST}/{app_id}/files/field-x", headers=key).status_code == 404
    finally:
        cleanup_yia([app_id])


# ---------- очередь push ----------


class Portal:
    def __init__(self):
        self.status = 200
        self.pushed: list[dict] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/auth/token":
            return httpx.Response(200, json={"access_token": "tok", "expires_in": 3600})
        self.pushed.append(__import__("json").loads(request.content))
        if self.status == 200:
            return httpx.Response(200, json={"success": True, "request_id": "rq"})
        return httpx.Response(
            self.status,
            json={"success": False, "request_id": "rq-err", "error": {"code": "x"}},
            headers={"X-Request-ID": "rq-err"},
        )


@pytest.fixture
def portal(monkeypatch):
    monkeypatch.setattr(settings, "YIA_API_URL", "https://portal.test")
    monkeypatch.setattr(settings, "YIA_CLIENT_ID", "client")
    monkeypatch.setattr(settings, "YIA_CLIENT_SECRET", "secret")
    monkeypatch.setattr(settings, "YIA_APPLICATIONS_PUSH_ENABLED", True)
    push.token_provider.invalidate()
    mock = Portal()
    yield mock, push.YiaPushClient(transport=httpx.MockTransport(mock))
    push.token_provider.invalidate()


def process(client, now=None) -> bool:
    return asyncio.run(push.process_one(client, session_factory=_Session, now=now))


def test_push_queue_retries_stops_and_succeeds(
    api, applicant, product_and_bank, portal, key, ip_allowed
):
    mock, client = portal
    product, bank = product_and_bank
    app_id = new_draft(api, applicant, product, bank)
    # Тестовая БД: в очереди оставляем только эту заявку.
    db_run(
        lambda s: s.execute(
            text("DELETE FROM yia_application_push_queue WHERE application_id <> :id"),
            {"id": app_id},
        )
    )
    try:
        mock.status = 503
        assert process(client)
        version, attempts, failed_at, status, locked = queue_row(app_id)
        assert (attempts, failed_at, status, locked) == (1, None, 503, None)
        # Следующая попытка — через минуту, не сейчас.
        assert not process(client)

        mock.status = 400
        assert process(client, now=datetime.now(UTC) + timedelta(minutes=2))
        _, attempts, failed_at, status, _ = queue_row(app_id)
        assert attempts == 2 and failed_at is not None and status == 400
        # «Не отправлено» больше не берётся…
        assert not process(client, now=datetime.now(UTC) + timedelta(days=2))

        # …пока заявка снова не изменится.
        set_updated_at({app_id: BASE})
        _, attempts, failed_at, _, _ = queue_row(app_id)
        assert attempts == 0 and failed_at is None

        mock.status = 200
        mock.pushed.clear()
        assert process(client)
        assert queue_row(app_id) is None
        # Push и list отдают один и тот же объект.
        listed = api.client.get(
            f"{LIST}?limit=500&updated_from=2099-01-01T00:00:00Z", headers=key
        ).json()["items"]
        assert mock.pushed == [i for i in listed if i["id"] == str(app_id)]
    finally:
        cleanup_yia([app_id])


def test_push_gives_up_after_24_hours(api, applicant, product_and_bank, portal, monkeypatch):
    mock, client = portal
    product, bank = product_and_bank
    app_id = new_draft(api, applicant, product, bank)
    db_run(
        lambda s: s.execute(
            text("DELETE FROM yia_application_push_queue WHERE application_id <> :id"),
            {"id": app_id},
        )
    )
    monkeypatch.setattr(push, "GIVE_UP_AFTER", timedelta(0))
    try:
        mock.status = 502
        assert process(client)
        _, attempts, failed_at, status, _ = queue_row(app_id)
        assert attempts == 1 and failed_at is not None and status == 502
    finally:
        cleanup_yia([app_id])


def test_disabled_push_clears_queue(api, applicant, product_and_bank, monkeypatch):
    product, bank = product_and_bank
    app_id = new_draft(api, applicant, product, bank)
    assert queue_row(app_id) is not None
    monkeypatch.setattr(settings, "YIA_APPLICATIONS_PUSH_ENABLED", False)
    sent = asyncio.run(push.run_once(push.YiaPushClient(), session_factory=_Session))
    assert sent == 0 and queue_row(app_id) is None


@pytest.mark.skipif(settings.SCORING_MODE != "auto_pass", reason="Нужен SCORING_MODE=auto_pass")
def test_submitted_application_with_council_bulletin(
    api, applicant, product_and_bank, role_ids, key, ip_allowed, photo_upload
):
    product, bank = product_and_bank
    fund, _ = api.staff(role_id=role_ids["FUND_OPERATOR"])
    api.staff(eimzo=True, role_id=role_ids["COUNCIL_MEMBER"])
    app_id = new_draft(api, applicant, product, bank)
    stage = product["stages"][0]
    number, photo, _ = stage["fields"]
    c = api.client
    c.put(
        f"/api/v1/applications/{app_id}/stages/{stage['id']}",
        headers=applicant,
        json={"values": {str(number["id"]): "1000"}},
    )
    assert (
        c.post(
            f"/api/v1/applications/{app_id}/fields/{photo['id']}/files",
            headers=applicant,
            files=photo_upload(),
        ).status_code
        == 201
    )
    assert c.post(f"/api/v1/applications/{app_id}/submit", headers=applicant).status_code == 200
    api.bulletin(fund, application_id=app_id)
    try:
        set_updated_at({app_id: BASE})
        [item] = [
            i
            for i in c.get(
                f"{LIST}?limit=500&updated_from=2099-01-01T00:00:00Z", headers=key
            ).json()["items"]
            if i["id"] == str(app_id)
        ]
        details = item["details"]
        assert item["status"]["code"] == "council_review"
        assert [h["event"] for h in details["status_history"]][:2] == ["created", "submitted"]
        assert details["scoring_attempts"] and details["scoring_attempts"][0]["result"] == "PASSED"
        [bulletin] = details["bulletins"]
        assert bulletin["signatures"] and "file_path" not in bulletin
        assert details["form"][0]["fields"][0]["value"] == "1000"
        assert details["submitted_at"] and item["attachments"][0]["id"].startswith("field-")
    finally:
        cleanup_yia([app_id])
