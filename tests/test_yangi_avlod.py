"""«Yangi avlod tadbirkorlari»: заявка с сайта без авторизации и обработка в админке."""

import pytest
from sqlalchemy import text

from tests.conftest import data, db_run

PUBLIC = "/api/v1/public/yangi-avlod/requests"
ADMIN = "/api/v1/marketing/yangi-avlod/requests"
PHONE = "+998990000101"


def body(**overrides) -> dict:
    return {
        "full_name": "  TEST Aliyev Vali  ",
        "birth_date": "2001-05-14",
        "gender": "MALE",
        "phone": PHONE,
        "region": "SAMARKAND",
        "business_name": "Vali Textile",
        "business_role": "FOUNDER",
        "activity_field": "Tikuvchilik",
        "product_description": "Tikuvchilik sexi: bolalar kiyimlari, 5 ta ish o'rni.",
        "business_form": "SOLE_PROPRIETOR",
        "language": "uz",
        **overrides,
    }


def legacy_body(**overrides) -> dict:
    """The old site form, still accepted until the new one is live."""
    return {
        "full_name": "TEST Eski Forma",
        "phone": "+998990000103",
        "about_self": "24 yosh, Samarqanddanman, savdoda 2 yil ishlaganman.",
        "about_business": "Tikuvchilik sexi ochmoqchiman, 5 ta ish o'rni yarataman.",
        "language": "uz",
        **overrides,
    }


@pytest.fixture
def cleanup():
    yield

    async def run(session):
        await session.execute(
            text("DELETE FROM yangi_avlod_requests WHERE full_name LIKE 'TEST %'")
        )

    db_run(run)


@pytest.fixture
def marketing(api, role_ids):
    headers, _ = api.staff(role_id=role_ids["MARKETING"], full_name="TEST Marketing YA")
    return headers


def find(client, headers, **params) -> list[dict]:
    return data(client.get(ADMIN, headers=headers, params={"per_page": 100, **params}))["items"]


def test_public_submit_and_admin_processing(client, marketing, cleanup):
    r = client.post(PUBLIC, json=body())
    assert r.status_code == 201, r.text

    items = find(client, marketing, search="0000101")
    assert len(items) == 1
    item = items[0]
    assert item["full_name"] == "TEST Aliyev Vali" and item["status"] == "NEW"
    assert item["language"] == "uz" and item["note"] is None
    assert item["birth_date"] == "2001-05-14" and item["gender"] == "MALE"
    assert item["region"] == "SAMARKAND" and item["business_form"] == "SOLE_PROPRIETOR"
    assert item["business_role_other"] is None and item["about_self"] is None
    assert item["id"] in [i["id"] for i in find(client, marketing, region="SAMARKAND")]
    assert item["id"] not in [i["id"] for i in find(client, marketing, region="NAVOIY")]
    assert item["id"] in [i["id"] for i in find(client, marketing, search="Vali Textile")]

    # Повтор с того же телефона за сутки обновляет заявку, а не плодит дубли
    r = client.post(
        PUBLIC,
        json=body(
            product_description="Yangi g'oya: onlayn do'kon ochmoqchiman.",
            business_role="OTHER",
            business_role_other="Hammuassis",
        ),
    )
    assert r.status_code == 201
    items = find(client, marketing, search="0000101")
    assert len(items) == 1 and items[0]["product_description"].startswith("Yangi g'oya")
    assert items[0]["business_role_other"] == "Hammuassis"

    # Бот заполнил скрытое поле — ответ обычный, но ничего не сохраняется
    r = client.post(PUBLIC, json=body(phone="+998990000102", website="http://spam"))
    assert r.status_code == 201
    assert find(client, marketing, search="0000102") == []

    # Неверные данные — 422
    # Old form still works and is stored as such
    assert client.post(PUBLIC, json=legacy_body()).status_code == 201
    old = find(client, marketing, search="0000103")[0]
    assert old["about_self"].startswith("24 yosh") and old["product_description"].startswith(
        "Tikuv"
    )
    assert old["region"] is None and old["birth_date"] is None

    for bad in (
        body(phone="901234567"),
        body(full_name="ab"),
        body(product_description="short"),
        body(language="de"),
        body(gender="X"),
        body(region="MOSCOW"),
        body(birth_date="2020-01-01"),
        body(business_role="OTHER"),
        body(business_form="OTHER", business_form_other=""),
        {k: v for k, v in body().items() if k != "region"},
        legacy_body(about_self=None),
        {**body(), "extra": 1},
    ):
        assert client.post(PUBLIC, json=bad).status_code == 422, bad

    counts = data(client.get(f"{ADMIN}/counts", headers=marketing))
    assert counts["NEW"] >= 1 and counts["total"] >= counts["NEW"]

    # Обработка: статус и заметка
    r = client.patch(
        f"{ADMIN}/{item['id']}",
        headers=marketing,
        json={"status": "CONTACTED", "note": " Qo'ng'iroq qilindi "},
    )
    assert r.status_code == 200, r.text
    updated = data(r)
    assert updated["status"] == "CONTACTED" and updated["note"] == "Qo'ng'iroq qilindi"
    assert updated["updated_by"] is not None
    assert item["id"] in [i["id"] for i in find(client, marketing, status="CONTACTED")]
    assert item["id"] not in [i["id"] for i in find(client, marketing, status="NEW")]

    # Обработанная заявка больше не обновляется повтором — приходит новая
    assert client.post(PUBLIC, json=body()).status_code == 201
    assert len(find(client, marketing, search="0000101")) == 2

    r = client.patch(f"{ADMIN}/{item['id']}", headers=marketing, json={"note": None})
    assert data(r)["note"] is None
    assert (
        client.patch(f"{ADMIN}/{item['id']}", headers=marketing, json={"status": "X"}).status_code
        == 422
    )

    assert client.delete(f"{ADMIN}/{item['id']}", headers=marketing).status_code == 200
    assert client.get(f"{ADMIN}/{item['id']}", headers=marketing).status_code == 404


def test_admin_requires_permission(client, api, role_ids):
    assert client.get(ADMIN).status_code == 401
    other, _ = api.staff(role_id=role_ids["FUND_OPERATOR"], full_name="TEST Fund YA")
    assert client.get(ADMIN, headers=other).status_code == 403
    reader, _ = api.staff(
        role_id=role_ids["MARKETING"], permissions=["yangi_avlod.read"], full_name="TEST Reader YA"
    )
    assert client.get(ADMIN, headers=reader).status_code == 200
    assert client.delete(f"{ADMIN}/1", headers=reader).status_code == 403
