from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from tests.conftest import data, db_run

BASE = "/api/v1/marketing/vacancies"
PUBLIC = "/api/v1/vacancies"


def body(name: str = "TEST Vacancy", **extra) -> dict:
    payload = {
        "translations": [
            {"language": "uz", "title": f"{name} uz", "description": "Vazifalar:\n- hisobot"},
        ],
        "department": "Moliya",
        "employment_type": "FULL_TIME",
        "contact_email": "hr@example.com",
    }
    payload.update(extra)
    return payload


@pytest.fixture
def staff(api, role_ids):
    headers, _ = api.staff(role_id=role_ids["HR_MANAGER"], full_name="TEST HR")
    created: list[int] = []
    yield headers, created

    async def run(session):
        await session.execute(text("DELETE FROM vacancies WHERE id = ANY(:ids)"), {"ids": created})

    if created:
        db_run(run)


def create(client, headers, created, **fields):
    r = client.post(BASE, headers=headers, json=body(**fields))
    if r.status_code == 201:
        created.append(data(r)["id"])
    return r


def shift(vacancy_id: int, days: float) -> None:
    """Сдвигает публикацию в прошлое, будто вакансия опубликована `days` дней назад."""

    async def run(session):
        await session.execute(
            text(
                "UPDATE vacancies SET publish_at = publish_at - make_interval(secs => :s), "
                "expires_at = expires_at - make_interval(secs => :s) WHERE id = :id"
            ),
            {"s": days * 86400, "id": vacancy_id},
        )

    db_run(run)


def public_ids(client, archived: bool = False) -> list[int]:
    r = client.get(f"{PUBLIC}?per_page=100&archived={str(archived).lower()}")
    return [v["id"] for v in data(r)["items"]]


def test_publish_now_lives_five_days_then_archive(client, staff):
    headers, created = staff
    r = create(client, headers, created)
    assert r.status_code == 201, r.text
    vacancy = data(r)
    assert vacancy["state"] == "ACTIVE"
    start = datetime.fromisoformat(vacancy["publish_at"])
    assert datetime.fromisoformat(vacancy["expires_at"]) - start == timedelta(days=5)
    assert vacancy["id"] in public_ids(client)
    assert vacancy["id"] not in public_ids(client, archived=True)

    shift(vacancy["id"], 4.9)
    assert vacancy["id"] in public_ids(client)

    shift(vacancy["id"], 0.2)
    assert vacancy["id"] not in public_ids(client)
    assert vacancy["id"] in public_ids(client, archived=True)
    detail = data(client.get(f"{PUBLIC}/{vacancy['id']}"))
    assert detail["archived"] is True
    assert data(client.get(f"{BASE}/{vacancy['id']}", headers=headers))["state"] == "ARCHIVED"

    # Повторная публикация — ещё 5 дней на сайте.
    r = client.patch(f"{BASE}/{vacancy['id']}", headers=headers, json={"status": "ACTIVE"})
    assert r.status_code == 200, r.text
    assert data(r)["state"] == "ACTIVE"
    assert vacancy["id"] in public_ids(client)


def test_archive_early_and_draft_hidden(client, staff):
    headers, created = staff
    vacancy_id = data(create(client, headers, created))["id"]
    r = client.patch(f"{BASE}/{vacancy_id}", headers=headers, json={"status": "ARCHIVED"})
    assert data(r)["state"] == "ARCHIVED"
    assert vacancy_id in public_ids(client, archived=True)
    # Архивную ещё раз в архив нельзя.
    r = client.patch(f"{BASE}/{vacancy_id}", headers=headers, json={"status": "ARCHIVED"})
    assert r.status_code == 400

    draft_id = data(create(client, headers, created, status="DRAFT"))["id"]
    assert client.get(f"{PUBLIC}/{draft_id}").status_code == 404
    assert draft_id not in public_ids(client) + public_ids(client, archived=True)
    states = {
        v["id"]: v["state"]
        for v in data(client.get(f"{BASE}?state=DRAFT", headers=headers))["items"]
    }
    assert states.get(draft_id) == "DRAFT"


def test_scheduled(client, staff):
    headers, created = staff
    r = create(client, headers, created, status="SCHEDULED")
    assert r.status_code == 400
    past = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
    assert create(client, headers, created, status="SCHEDULED", publish_at=past).status_code == 400

    future = datetime.now(UTC) + timedelta(days=2)
    vacancy = data(
        create(client, headers, created, status="SCHEDULED", publish_at=future.isoformat())
    )
    assert vacancy["state"] == "SCHEDULED"
    assert datetime.fromisoformat(vacancy["expires_at"]) - future == timedelta(days=5)
    assert client.get(f"{PUBLIC}/{vacancy['id']}").status_code == 404


def test_translations_and_fields(client, staff):
    headers, created = staff
    r = client.post(
        BASE,
        headers=headers,
        json=body(translations=[{"language": "ru", "title": "Только ru", "description": "x"}]),
    )
    assert r.status_code == 422  # без uz нельзя
    assert create(client, headers, created, apply_url="ftp://x").status_code == 422

    vacancy_id = data(create(client, headers, created))["id"]
    r = client.patch(
        f"{BASE}/{vacancy_id}",
        headers=headers,
        json={
            "translations": [
                {"language": "uz", "title": "Yangi nom", "description": "Matn"},
                {"language": "ru", "title": "Новое название", "description": "Текст"},
            ],
            "salary": "Kelishiladi",
            "department": None,
        },
    )
    assert r.status_code == 200, r.text
    v = data(r)
    assert sorted(t["language"] for t in v["translations"]) == ["ru", "uz"]
    assert v["salary"] == "Kelishiladi" and v["department"] is None
    assert v["contact_email"] == "hr@example.com"

    r = client.patch(
        f"{BASE}/{vacancy_id}",
        headers=headers,
        json={"translations": [{"language": "uz", "title": "Faqat uz", "description": "Matn"}]},
    )
    assert [t["language"] for t in data(r)["translations"]] == ["uz"]

    assert client.delete(f"{BASE}/{vacancy_id}", headers=headers).status_code == 200
    assert client.get(f"{BASE}/{vacancy_id}", headers=headers).status_code == 404


def test_permissions(client, api, role_ids, staff):
    headers, created = staff
    marketing, _ = api.staff(role_id=role_ids["MARKETING"], full_name="TEST Marketing")
    assert client.get(BASE, headers=marketing).status_code == 403
    assert client.post(BASE, headers=marketing, json=body()).status_code == 403

    anonymous = client.post(BASE, json=body())
    assert anonymous.status_code in (401, 403)
