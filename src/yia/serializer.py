"""Единственный сериализатор заявки для YIA Portal (раздел 2 спецификации).

И push, и list строят объект заявки только через ``serialize_application``, поэтому
оба канала всегда отдают одно и то же. Всё, что есть в БД о заявке и заявителе и не
попало в стандартные поля, уходит в ``details`` / ``applicant.details`` под своими
именами колонок: новые колонки моделей попадают туда автоматически.

Не отправляются только: пароль пользователя (``hashed_password``) и пути файлов на
диске сервера (``storage_path`` / ``file_path``) — вместо путей есть ``attachments[].url``.
"""

from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal
from enum import Enum
from typing import Any

from sqlalchemy import inspect as sa_inspect

from src.account.models.user_model import UserORM
from src.application.enums import ApplicationStatus
from src.application.field_values import chosen_option_ids
from src.application.mappers import _rejection_reason
from src.application.models.application_model import ApplicationORM
from src.application.visibility import visible
from src.config import settings
from src.product.enums import Language

# Узбекистан без перехода на летнее время: всегда +05:00.
TASHKENT = timezone(timedelta(hours=5))

# Колонки, которые никогда не уходят наружу.
SECRET_COLUMNS = {"hashed_password"}
# Пути файлов на диске сервера: заменены ссылками attachments[].url.
PATH_COLUMNS = {"storage_path", "file_path"}
# Служебные колонки профиля, меняющиеся при каждом входе: не данные заявителя
# (иначе каждый вход пользователя менял бы updated_at всех его заявок).
PROFILE_VOLATILE = {"last_login_at", "updated_at"}

STATUS_NAMES: dict[ApplicationStatus, str] = {
    ApplicationStatus.DRAFT: "Qoralama",
    ApplicationStatus.SUBMITTED: "Yuborilgan",
    ApplicationStatus.SCORING_IN_PROGRESS: "Skoring tekshiruvida",
    ApplicationStatus.SCORING_FAILED: "Skoringdan oʻtmagan",
    ApplicationStatus.ELIGIBILITY_FAILED: "Jamgʻarma talablariga mos emas",
    ApplicationStatus.FUND_REVIEW: "Jamgʻarma koʻrib chiqmoqda",
    ApplicationStatus.FUND_REJECTED: "Jamgʻarma rad etgan",
    ApplicationStatus.COUNCIL_REVIEW: "Kengash koʻrib chiqmoqda",
    ApplicationStatus.COUNCIL_APPROVED: "Kengash maʼqullagan",
    ApplicationStatus.COUNCIL_REJECTED: "Kengash rad etgan",
    ApplicationStatus.SENT_TO_BANK: "Bankka yuborilgan",
    ApplicationStatus.BANK_REVIEW: "Bank koʻrib chiqmoqda",
    ApplicationStatus.BANK_APPROVED: "Bank maʼqullagan",
    ApplicationStatus.BANK_REJECTED: "Bank rad etgan",
    ApplicationStatus.COMPLETED: "Yakunlangan",
    ApplicationStatus.READY_FOR_BANK: "Bankka yuborishga tayyor (eski jarayon)",
    ApplicationStatus.DEMAND_DOCUMENT_CREATED: "Talabnoma yaratilgan (eski jarayon)",
    ApplicationStatus.RESOURCE_ALLOCATION: "Mablagʻ ajratish (eski jarayon)",
}

# Заявки до появления продуктов (фиксированная анкета) — без product_id.
LEGACY_TYPE = {"code": "legacy_form", "name": "Moliyalashtirish uchun ariza (eski anketa)"}

# Колонки заявки, которые уже стоят в стандартных полях объекта.
_TOP_LEVEL_COLUMNS = {
    "id",
    "number",
    "status",
    "created_at",
    "updated_at",
    "project_description",  # → text
    "applicant_full_name",
    "applicant_phone",
    "applicant_passport",
    "applicant_pinfl",
    "applicant_email",
    "applicant_gender",
    "applicant_date_of_birth",
    "applicant_inn",  # → applicant.details.inn
}


# ---------- общие преобразования ----------


def fmt_datetime(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    # Полная точность (микросекунды): на ней держится сортировка list.
    return value.astimezone(TASHKENT).isoformat(timespec="microseconds")


def jsonable(value: Any) -> Any:
    if isinstance(value, datetime):
        return fmt_datetime(value)
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Decimal):
        # Строкой: без потери точности денежных сумм.
        return format(value, "f")
    if isinstance(value, list | tuple | set):
        return [jsonable(v) for v in value]
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    return value


def columns(obj: Any, exclude: set[str] = frozenset()) -> dict[str, Any]:
    """Все колонки ORM-объекта под своими именами (кроме секретов и путей на диске)."""
    skip = SECRET_COLUMNS | PATH_COLUMNS | set(exclude)
    return {
        attr.key: jsonable(getattr(obj, attr.key))
        for attr in sa_inspect(obj).mapper.column_attrs
        if attr.key not in skip
    }


def names(translations) -> dict[str, str]:
    return {t.language.value: t.name for t in translations}


def uz_name(translations) -> str | None:
    by_lang = {t.language: t.name for t in translations}
    return (
        by_lang.get(Language.UZ) or by_lang.get(Language.RU) or next(iter(by_lang.values()), None)
    )


def actor(user: UserORM | None) -> dict | None:
    if user is None:
        return None
    return {"id": user.id, "full_name": user.full_name}


def file_url(application_id: int, attachment_id: str) -> str:
    base = settings.YIA_PUBLIC_BASE_URL.rstrip("/")
    return f"{base}{settings.API_PREFIX}/yia/applications/{application_id}/files/{attachment_id}"


# ---------- части объекта ----------


def _type(application: ApplicationORM) -> dict:
    product = application.product
    if product is None:
        return dict(LEGACY_TYPE)
    return {"code": f"product_{product.id}", "name": uz_name(product.translations)}


def _status(status: ApplicationStatus) -> dict:
    return {"code": status.value.lower(), "name": STATUS_NAMES.get(status, status.value)}


def _snapshot(application: ApplicationORM, column: str, profile_attr: str) -> Any:
    """Снимок заявки; пусто в снимке (старые заявки) — текущий профиль."""
    value = getattr(application, column)
    if value is None and application.applicant is not None:
        value = getattr(application.applicant, profile_attr)
    return value


def _applicant(application: ApplicationORM) -> dict:
    profile = application.applicant
    gender = _snapshot(application, "applicant_gender", "gender")
    birth = _snapshot(application, "applicant_date_of_birth", "date_of_birth")
    region = profile.region if profile is not None else None
    return {
        "pinfl": _snapshot(application, "applicant_pinfl", "pinfl"),
        # Ф.И.О. хранится одной строкой (как пришло из YIA SSO), по частям — нет.
        "last_name": None,
        "first_name": None,
        "patronymic": None,
        "full_name": _snapshot(application, "applicant_full_name", "full_name"),
        "birth_date": birth.isoformat() if birth else None,
        "gender": gender.value.lower() if gender else None,
        "passport": _snapshot(application, "applicant_passport", "passport_number"),
        "phone": _snapshot(application, "applicant_phone", "phone"),
        "email": _snapshot(application, "applicant_email", "email"),
        # Адрес проживания не хранится; есть только название региона из профиля YIA SSO.
        "address": (
            {
                "region_soato": None,
                "region_name": region,
                "district_soato": None,
                "district_name": None,
                "makhalla_name": None,
                "text": None,
            }
            if region
            else None
        ),
        "details": {
            "inn": _snapshot(application, "applicant_inn", "inn"),
            # Текущий профиль пользователя-заявителя (все колонки, кроме пароля).
            "profile": (
                columns(profile, exclude=PROFILE_VOLATILE) if profile is not None else None
            ),
        },
    }


def _attachments(application: ApplicationORM, bulletins: list) -> list[dict]:
    items: list[dict] = []

    def add(kind: str, obj_id: int, name: str, mime: str | None, size: int | None) -> None:
        attachment_id = f"{kind}-{obj_id}"
        items.append(
            {
                "id": attachment_id,
                "name": name,
                "mime_type": mime,
                "size": size,
                "url": file_url(application.id, attachment_id),
            }
        )

    for f in application.field_files:
        add("field", f.id, f.file_name, f.content_type, f.size)
    for d in application.documents:
        add("document", d.id, d.file_name, d.content_type, d.size)
    for p in application.photos:
        add("photo", p.id, p.file_name, p.content_type, p.size)
    demand = application.demand_document
    if demand is not None and demand.file_path:
        add("demand", demand.id, f"{demand.number}.pdf", "application/pdf", None)
    for b in bulletins:
        if b.file_path:
            add(
                "bulletin",
                b.id,
                b.file_name or f"bulletin-{b.id}",
                b.file_content_type,
                b.file_size,
            )
    return items


def _form(application: ApplicationORM) -> list[dict]:
    """Ответы анкеты продукта по этапам: названия полей, значения, выбранные варианты,
    файлы. Поля без ответа не включаются; visible=false — ответ остался в скрытом поле."""
    product = application.product
    if product is None:
        return []
    values = {v.field_id: v for v in application.field_values}
    files: dict[int, list[str]] = {}
    for f in application.field_files:
        files.setdefault(f.field_id, []).append(f"field-{f.id}")
    shown = visible(product, {k: v.value for k, v in values.items()})

    stages = []
    for stage in product.stages:
        fields = []
        for field in stage.fields:
            answer = values.get(field.id)
            if answer is None and field.id not in files:
                continue
            chosen = chosen_option_ids(field, answer.value if answer else None)
            fields.append(
                {
                    "field_id": field.id,
                    "field_type": field.field_type.value,
                    "name": names(field.translations),
                    "is_required": field.is_required,
                    "visible": shown.field(field),
                    "value": answer.value if answer else None,
                    "selected_options": [
                        {"id": o.id, "name": names(o.translations)}
                        for o in field.options
                        if o.id in chosen
                    ],
                    "attachment_ids": files.get(field.id, []),
                    "updated_at": fmt_datetime(answer.updated_at) if answer else None,
                }
            )
        if fields:
            stages.append(
                {
                    "stage_id": stage.id,
                    "number": stage.number,
                    "name": names(stage.translations),
                    "visible": shown.stage(stage),
                    "fields": fields,
                }
            )
    return stages


def _product(application: ApplicationORM) -> dict | None:
    product = application.product
    if product is None:
        return None
    category = product.category
    return {
        "id": product.id,
        "name": names(product.translations),
        "status": product.status.value,
        "category": (
            {"id": category.id, "name": names(category.translations)} if category else None
        ),
    }


def _details(application: ApplicationORM, bulletins: list) -> dict:
    details = columns(application, exclude=_TOP_LEVEL_COLUMNS)
    demand = application.demand_document
    allocation = application.resource_allocation
    details.update(
        {
            "rejection_reason": _rejection_reason(application),
            "product": _product(application),
            "bank": columns(application.bank) if application.bank else None,
            "form": _form(application),
            "founders": [columns(f) for f in application.founders],
            "status_history": [
                {**columns(h), "actor": actor(h.actor)} for h in application.status_history
            ],
            "scoring_attempts": [
                {**columns(s), "recorded_by": actor(s.recorded_by)}
                for s in application.scoring_attempts
            ],
            "council_assignments": [
                {
                    **columns(c),
                    "council_member": actor(c.council_member),
                    "assigned_by": actor(c.assigned_by),
                }
                for c in application.council_assignments
            ],
            "demand_document": (
                {
                    **columns(demand),
                    "attachment_id": f"demand-{demand.id}" if demand.file_path else None,
                }
                if demand
                else None
            ),
            "resource_allocation": (
                {**columns(allocation), "allocated_by": actor(allocation.allocated_by)}
                if allocation
                else None
            ),
            "bulletins": [
                {
                    **columns(b),
                    "attachment_id": f"bulletin-{b.id}" if b.file_path else None,
                    "signatures": [columns(s) for s in b.signatures],
                }
                for b in bulletins
            ],
            "bank_accepted_by": actor(application.bank_accepted_by),
            "bank_decided_by": actor(application.bank_decided_by),
            "sent_to_council_by": actor(application.sent_to_council_by),
        }
    )
    return details


# ---------- объект заявки ----------


def serialize_application(application: ApplicationORM, bulletins: list | None = None) -> dict:
    """Объект заявки (раздел 2). ORM должен быть загружен со всеми связями
    (см. YiaApplicationRepository.load); bulletins — бюллетени Совета по заявке."""
    bulletins = bulletins or []
    return {
        "id": str(application.id),
        "number": application.number,
        "type": _type(application),
        "status": _status(application.status),
        "created_at": fmt_datetime(application.created_at),
        "updated_at": fmt_datetime(application.updated_at),
        "is_deleted": False,
        "text": application.project_description,
        "applicant": _applicant(application),
        "attachments": _attachments(application, bulletins),
        "details": _details(application, bulletins),
    }


def tombstone_payload(payload: dict, deleted_at: datetime) -> dict:
    """Последняя версия удалённой заявки: is_deleted=true, updated_at — время удаления.
    Файлы удаляются вместе с заявкой, поэтому attachments пустой."""
    return {
        **payload,
        "is_deleted": True,
        "updated_at": fmt_datetime(deleted_at),
        "attachments": [],
    }
