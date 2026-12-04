"""Интеграция заявок с YIA Portal: проверки без БД (сериализатор, курсор, push-клиент)."""

import re
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import httpx
import pytest

from src.account.models.user_model import Gender, UserORM
from src.application.enums import ApplicationStatus, SubjectType
from src.application.models.answer_model import ApplicationFieldFileORM, ApplicationFieldValueORM
from src.application.models.application_model import ApplicationORM
from src.application.models.bank_model import BankORM
from src.application.models.status_history_model import StatusHistoryORM
from src.config import settings
from src.product.enums import FieldType, Language, ProductStatus
from src.product.models.product_model import (
    ProductCategoryORM,
    ProductCategoryTranslationORM,
    ProductFieldOptionORM,
    ProductFieldOptionTranslationORM,
    ProductFieldORM,
    ProductFieldTranslationORM,
    ProductORM,
    ProductStageORM,
    ProductStageTranslationORM,
    ProductTranslationORM,
)
from src.yia import push
from src.yia.apis.yia_api import decode_cursor, encode_cursor, parse_limit, parse_updated_from
from src.yia.auth import YiaError, generate_key, hash_key
from src.yia.serializer import serialize_application, tombstone_payload

# Формат даты-времени спецификации: смещение +05:00 и микросекунды.
DATETIME_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}\+05:00$")

APPLICATION_KEYS = {
    "id",
    "number",
    "type",
    "status",
    "created_at",
    "updated_at",
    "is_deleted",
    "text",
    "applicant",
    "attachments",
    "details",
}
APPLICANT_KEYS = {
    "pinfl",
    "last_name",
    "first_name",
    "patronymic",
    "full_name",
    "birth_date",
    "gender",
    "passport",
    "phone",
    "email",
    "address",
    "details",
}
ADDRESS_KEYS = {
    "region_soato",
    "region_name",
    "district_soato",
    "district_name",
    "makhalla_name",
    "text",
}


def tr(cls, uz: str, ru: str, **fk):
    return [cls(language=Language.UZ, name=uz, **fk), cls(language=Language.RU, name=ru, **fk)]


def build_application() -> ApplicationORM:
    """Заявка в памяти (без БД) со всеми видами связанных данных. Данные вымышленные."""
    user = UserORM(
        id=7,
        username="test_user",
        hashed_password="SECRET-HASH",
        sso_sub="sub-7",
        full_name="TESTOV TEST TESTOVICH",
        pinfl="01234567890123",
        phone="+998900000000",
        passport_number="AA0000000",
        inn="123456789",
        email="test@example.com",
        gender=Gender.FEMALE,
        date_of_birth=date(2000, 1, 2),
        region="Toshkent shahri",
        last_login_at=datetime(2026, 12, 1, tzinfo=UTC),
    )
    option_a = ProductFieldOptionORM(id=31, sort_order=0)
    option_a.translations = tr(ProductFieldOptionTranslationORM, "Ha", "Да")
    option_b = ProductFieldOptionORM(id=32, sort_order=1)
    option_b.translations = tr(ProductFieldOptionTranslationORM, "Yoʻq", "Нет")
    amount = ProductFieldORM(id=21, field_type=FieldType.NUMBER, is_required=True, sort_order=0)
    amount.translations = tr(ProductFieldTranslationORM, "Summa", "Сумма")
    choice = ProductFieldORM(id=22, field_type=FieldType.SELECT, is_required=True, sort_order=1)
    choice.translations = tr(ProductFieldTranslationORM, "Tanlov", "Выбор")
    choice.options = [option_a, option_b]
    photo = ProductFieldORM(id=23, field_type=FieldType.PHOTO, is_required=False, sort_order=2)
    photo.translations = tr(ProductFieldTranslationORM, "Surat", "Фото")
    empty = ProductFieldORM(id=24, field_type=FieldType.STRING, is_required=False, sort_order=3)
    empty.translations = tr(ProductFieldTranslationORM, "Izoh", "Комментарий")
    stage = ProductStageORM(id=11, number=1)
    stage.translations = tr(ProductStageTranslationORM, "Loyiha", "Проект")
    stage.fields = [amount, choice, photo, empty]
    category = ProductCategoryORM(id=3)
    category.translations = tr(ProductCategoryTranslationORM, "Grantlar", "Гранты")
    product = ProductORM(id=5, status=ProductStatus.PUBLISHED, category=category)
    product.translations = tr(ProductTranslationORM, "Grant olish", "Получение гранта")
    product.stages = [stage]

    created = datetime(2026, 12, 4, 5, 15, 30, tzinfo=UTC)
    application = ApplicationORM(
        id=123,
        number="JG-2026-000123",
        applicant_id=user.id,
        applicant=user,
        status=ApplicationStatus.FUND_REVIEW,
        applicant_full_name="TESTOV TEST TESTOVICH",
        applicant_phone="+998901111111",
        applicant_passport="AB1111111",
        applicant_pinfl="01234567890123",
        applicant_inn="123456789",
        applicant_email=None,
        applicant_gender=Gender.MALE,
        applicant_date_of_birth=date(2001, 5, 17),
        product_id=product.id,
        product=product,
        subject_type=SubjectType.SELF_EMPLOYED,
        bank=BankORM(id=2, code="test_bank", name="Test bank", allowed_subject_types=[]),
        bank_id=2,
        project_requested_amount=Decimal("150000000.50"),
        project_description=None,
        location_confirmed=False,
        scoring_retry_required=False,
        submitted_at=created,
        created_at=created,
        updated_at=created + timedelta(minutes=44, microseconds=123456),
    )
    application.field_values = [
        ApplicationFieldValueORM(id=1, field_id=21, value="150000000", updated_at=created),
        ApplicationFieldValueORM(id=2, field_id=22, value="31", updated_at=created),
    ]
    application.field_files = [
        ApplicationFieldFileORM(
            id=41,
            application_id=123,
            field_id=23,
            file_name="photo.png",
            storage_path="applications/123/fields/secret-name.png",
            content_type="image/png",
            size=1234,
            created_at=created,
        )
    ]
    application.status_history = [
        StatusHistoryORM(
            id=9,
            application_id=123,
            from_status=ApplicationStatus.SCORING_IN_PROGRESS,
            to_status=ApplicationStatus.FUND_REVIEW,
            event="scoring_passed",
            actor=None,
            created_at=created,
        )
    ]
    return application


def test_serializer_matches_section_2():
    obj = serialize_application(build_application())

    assert set(obj) == APPLICATION_KEYS
    assert obj["id"] == "123" and obj["number"] == "JG-2026-000123"
    assert obj["type"] == {"code": "product_5", "name": "Grant olish"}
    assert obj["status"] == {"code": "fund_review", "name": "Jamgʻarma koʻrib chiqmoqda"}
    assert DATETIME_RE.match(obj["created_at"]) and DATETIME_RE.match(obj["updated_at"])
    assert obj["created_at"] == "2026-12-04T10:15:30.000000+05:00"
    assert obj["updated_at"] == "2026-12-04T10:59:30.123456+05:00"
    assert obj["is_deleted"] is False
    assert obj["text"] is None

    applicant = obj["applicant"]
    assert set(applicant) == APPLICANT_KEYS
    # Снимок заявки, а не текущий профиль.
    assert applicant["pinfl"] == "01234567890123" and isinstance(applicant["pinfl"], str)
    assert applicant["phone"] == "+998901111111"
    assert applicant["passport"] == "AB1111111"
    assert applicant["gender"] == "male"
    assert applicant["birth_date"] == "2001-05-17"
    # Пусто в снимке — значение профиля; пусто везде — null, не "".
    assert applicant["email"] == "test@example.com"
    assert applicant["last_name"] is None and applicant["full_name"] == "TESTOV TEST TESTOVICH"
    assert set(applicant["address"]) == ADDRESS_KEYS
    assert applicant["address"]["region_name"] == "Toshkent shahri"
    assert applicant["address"]["region_soato"] is None
    assert applicant["details"]["inn"] == "123456789"
    profile = applicant["details"]["profile"]
    assert profile["sso_sub"] == "sub-7" and profile["gender"] == "FEMALE"
    assert "hashed_password" not in profile and "last_login_at" not in profile

    [attachment] = obj["attachments"]
    assert attachment == {
        "id": "field-41",
        "name": "photo.png",
        "mime_type": "image/png",
        "size": 1234,
        "url": f"{settings.YIA_PUBLIC_BASE_URL.rstrip('/')}/api/v1/yia/applications/123/files/field-41",
    }

    details = obj["details"]
    # Все колонки заявки, не вошедшие в стандартные поля, — под своими именами.
    assert details["subject_type"] == "SELF_EMPLOYED"
    assert details["project_requested_amount"] == "150000000.50"
    assert details["submitted_at"] == "2026-12-04T10:15:30.000000+05:00"
    assert details["bank"]["code"] == "test_bank"
    assert details["product"]["name"] == {"uz": "Grant olish", "ru": "Получение гранта"}
    assert details["status_history"][0]["event"] == "scoring_passed"
    [stage] = details["form"]
    assert [f["field_id"] for f in stage["fields"]] == [21, 22, 23]
    choice = stage["fields"][1]
    assert choice["value"] == "31"
    assert choice["selected_options"] == [{"id": 31, "name": {"uz": "Ha", "ru": "Да"}}]
    assert stage["fields"][2]["attachment_ids"] == ["field-41"]
    # Стандартные поля не дублируются, путь на диске и пароль не отправляются.
    for key in ("id", "status", "applicant_pinfl", "project_description"):
        assert key not in details
    text = repr(obj)
    assert "SECRET-HASH" not in text and "secret-name" not in text


def test_serializer_legacy_application_without_product():
    application = build_application()
    application.product = None
    application.product_id = None
    application.applicant_email = None
    application.applicant.email = None
    application.applicant.region = None
    obj = serialize_application(application)
    assert obj["type"]["code"] == "legacy_form"
    assert obj["details"]["form"] == [] and obj["details"]["product"] is None
    assert obj["applicant"]["email"] is None and obj["applicant"]["address"] is None


def test_tombstone_payload():
    obj = serialize_application(build_application())
    deleted_at = datetime(2026, 12, 5, 0, 0, 0, 1, tzinfo=UTC)
    tomb = tombstone_payload(obj, deleted_at)
    assert tomb["is_deleted"] is True
    assert tomb["updated_at"] == "2026-12-05T05:00:00.000001+05:00"
    assert tomb["attachments"] == []
    assert set(tomb) == APPLICATION_KEYS and tomb["id"] == "123"


# ---------- курсор и параметры ----------


def test_cursor_roundtrip_keeps_microseconds():
    key = (datetime(2026, 12, 4, 6, 0, 0, 123456, tzinfo=UTC), 42)
    assert decode_cursor(encode_cursor(key)) == key


@pytest.mark.parametrize("cursor", ["", "garbage!", "eyJ1IjoxfQ", "e30", "bm90LWpzb24"])
def test_broken_cursor_is_400(cursor):
    with pytest.raises(YiaError) as exc:
        decode_cursor(cursor)
    assert exc.value.status_code == 400


@pytest.mark.parametrize("raw", ["0", "501", "-1", "abc", "1.5"])
def test_limit_out_of_range_is_400(raw):
    with pytest.raises(YiaError) as exc:
        parse_limit(raw)
    assert exc.value.status_code == 400


def test_limit_and_updated_from_parsing():
    assert parse_limit(None) == 100 and parse_limit("500") == 500 and parse_limit("1") == 1
    expected = datetime(2026, 12, 1, tzinfo=UTC) - timedelta(hours=5)
    # «+» смещения, пришедший без экранирования (стал пробелом), тоже принимается.
    assert parse_updated_from("2026-12-01T00:00:00+05:00") == expected
    assert parse_updated_from("2026-12-01T00:00:00 05:00") == expected
    assert parse_updated_from("2026-12-01T00:00:00") == expected
    with pytest.raises(YiaError):
        parse_updated_from("yesterday")


def test_api_key_is_random_and_hashed():
    key = generate_key()
    assert key.startswith("yfk_") and len(key) >= 4 + 43
    assert generate_key() != key
    assert len(hash_key(key)) == 64 and key not in hash_key(key)


# ---------- push-клиент ----------


class Portal:
    """Мок портала: токен + push. responses — ответы на push по порядку."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.token_calls = 0
        self.push_calls = 0

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/auth/token":
            self.token_calls += 1
            return httpx.Response(
                200, json={"access_token": f"tok-{self.token_calls}", "expires_in": 3600}
            )
        self.push_calls += 1
        assert request.headers["Authorization"] == f"Bearer tok-{self.token_calls}"
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


@pytest.fixture
def portal_settings(monkeypatch):
    monkeypatch.setattr(settings, "YIA_API_URL", "https://portal.test")
    monkeypatch.setattr(settings, "YIA_CLIENT_ID", "client")
    monkeypatch.setattr(settings, "YIA_CLIENT_SECRET", "secret")
    push.token_provider.invalidate()
    yield
    push.token_provider.invalidate()


def run_push(portal: Portal):
    import asyncio

    client = push.YiaPushClient(transport=httpx.MockTransport(portal))
    return asyncio.run(client.push({"id": "1"}))


def error(status, code, headers=None):
    return httpx.Response(
        status,
        json={"success": False, "request_id": "rq-1", "error": {"code": code, "message": "x"}},
        headers=headers,
    )


def test_push_ok(portal_settings):
    portal = Portal(
        httpx.Response(
            200, json={"success": True, "request_id": "rq-ok"}, headers={"X-Request-ID": "rq-ok"}
        )
    )
    result = run_push(portal)
    assert (result.outcome, result.http_status, result.request_id) == ("ok", 200, "rq-ok")
    assert portal.token_calls == 1


@pytest.mark.parametrize("status", [500, 502, 503])
def test_push_5xx_retries(portal_settings, status):
    result = run_push(Portal(httpx.Response(status, text="oops")))
    assert result.outcome == "retry" and result.http_status == status


def test_push_timeout_and_network_errors_retry(portal_settings):
    assert run_push(Portal(httpx.ReadTimeout("slow"))).outcome == "retry"
    push.token_provider.invalidate()  # новый мок портала — свои токены
    assert run_push(Portal(httpx.ConnectError("down"))).outcome == "retry"


@pytest.mark.parametrize(
    ("status", "code"),
    [(400, "validation_error"), (403, "ip_not_allowed"), (403, "insufficient_scope")],
)
def test_push_400_and_403_stop(portal_settings, status, code):
    portal = Portal(error(status, code))
    result = run_push(portal)
    assert result.outcome == "stop" and result.request_id == "rq-1"
    assert portal.push_calls == 1


def test_push_401_refreshes_token_and_resends_once(portal_settings):
    portal = Portal(error(401, "invalid_token"), httpx.Response(200, json={"success": True}))
    result = run_push(portal)
    assert result.outcome == "ok"
    assert portal.token_calls == 2 and portal.push_calls == 2


def test_push_401_twice_is_retried_later(portal_settings):
    portal = Portal(error(401, "invalid_token"), error(401, "invalid_token"))
    result = run_push(portal)
    assert result.outcome == "retry" and portal.push_calls == 2


def test_push_429_uses_retry_after(portal_settings):
    result = run_push(Portal(error(429, "rate_limited", {"Retry-After": "120"})))
    assert result.outcome == "retry" and result.retry_after == 120


def test_token_is_reused_between_pushes(portal_settings):
    portal = Portal(httpx.Response(200, json={}), httpx.Response(200, json={}))
    run_push(portal)
    run_push(portal)
    assert portal.token_calls == 1 and portal.push_calls == 2


def test_retry_schedule():
    minutes = [push.retry_delay(n).total_seconds() / 60 for n in range(1, 7)]
    assert minutes == [1, 5, 15, 60, 60, 60]
    assert push.GIVE_UP_AFTER == timedelta(hours=24)


def test_ip_allow_list(monkeypatch):
    from src.yia.auth import client_ip_allowed

    monkeypatch.setattr(settings, "YIA_LIST_ALLOWED_IPS", "203.0.113.10, 198.51.100.0/24")
    assert client_ip_allowed("203.0.113.10")
    assert client_ip_allowed("198.51.100.77")
    assert not client_ip_allowed("203.0.113.11")
    assert not client_ip_allowed("testclient") and not client_ip_allowed(None)
    # Пустой список — доступ закрыт для всех.
    monkeypatch.setattr(settings, "YIA_LIST_ALLOWED_IPS", "")
    assert not client_ip_allowed("203.0.113.10")
