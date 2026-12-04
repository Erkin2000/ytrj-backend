"""API для YIA Portal: список всех заявок (keyset) и файлы заявок (раздел 4 спецификации).

Не публикуется в /docs: описан в YIA_ARIZALAR_API.md, который передаётся порталу.
"""

import base64
import binascii
import json
import uuid
from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse

from src.common.dependencies import DBDep
from src.config import settings
from src.yia.auth import YiaError, authenticate
from src.yia.repository import YiaApplicationRepository
from src.yia.serializer import TASHKENT

router = APIRouter(prefix="/yia", include_in_schema=False)

DEFAULT_LIMIT = 100
MAX_LIMIT = 500


# ---------- курсор ----------


def encode_cursor(key: tuple[datetime, int]) -> str:
    updated_at, application_id = key
    raw = json.dumps(
        {"u": updated_at.astimezone(UTC).isoformat(timespec="microseconds"), "i": application_id},
        separators=(",", ":"),
    )
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def decode_cursor(cursor: str) -> tuple[datetime, int]:
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded.encode()).decode())
        updated_at = datetime.fromisoformat(data["u"])
        application_id = data["i"]
        if updated_at.tzinfo is None or type(application_id) is not int:
            raise ValueError
        return updated_at, application_id
    except (ValueError, KeyError, TypeError, binascii.Error, UnicodeDecodeError):
        raise YiaError(400, "invalid_cursor", "Cursor is malformed.") from None


# ---------- параметры ----------


def parse_limit(raw: str | None) -> int:
    if raw is None:
        return DEFAULT_LIMIT
    if not raw.strip().isdigit() or not 1 <= int(raw) <= MAX_LIMIT:
        raise YiaError(400, "invalid_request", f"limit must be an integer 1..{MAX_LIMIT}.")
    return int(raw)


def parse_updated_from(raw: str | None) -> datetime | None:
    if raw is None or not raw.strip():
        return None
    # Неэкранированный «+» смещения в query превращается в пробел.
    text = raw.strip().replace(" ", "+")
    try:
        value = datetime.fromisoformat(text)
    except ValueError:
        raise YiaError(
            400, "invalid_request", "updated_from must be an ISO 8601 date-time."
        ) from None
    # Без смещения — время Ташкента.
    return value if value.tzinfo else value.replace(tzinfo=TASHKENT)


# ---------- endpoints ----------


@router.get("/applications")
async def list_applications(request: Request, db: DBDep):
    await authenticate(request, db.session)
    params = request.query_params
    limit = parse_limit(params.get("limit"))
    cursor = params.get("cursor")
    after = decode_cursor(cursor) if cursor else None
    updated_from = None if after else parse_updated_from(params.get("updated_from"))

    items, last_key = await YiaApplicationRepository(db.session).page(
        limit, after=after, updated_from=updated_from
    )
    return JSONResponse(
        {"items": items, "next_cursor": encode_cursor(last_key) if last_key else None},
        headers={"X-Request-ID": str(uuid.uuid4())},
    )


@router.get("/applications/{application_id}/files/{attachment_id}")
async def get_application_file(
    application_id: str, attachment_id: str, request: Request, db: DBDep
):
    await authenticate(request, db.session)
    found = None
    if application_id.isdigit():
        found = await YiaApplicationRepository(db.session).find_file(
            int(application_id), attachment_id
        )
    path = _resolve(found[0]) if found else None
    if found is None or path is None:
        raise YiaError(404, "not_found", "File not found.")
    _, name, mime = found
    return FileResponse(
        path,
        media_type=mime or "application/octet-stream",
        filename=name,
        headers={"X-Request-ID": str(uuid.uuid4())},
    )


def _resolve(stored: str) -> Path | None:
    """Путь файла внутри MEDIA_PATH (относительный — от него) или None."""
    root = settings.media_dir.resolve()
    path = Path(stored)
    path = (path if path.is_absolute() else root / path).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        return None
    return path


# ---------- ошибки ----------


async def yia_error_handler(_: Request, exc: YiaError) -> JSONResponse:
    request_id = str(uuid.uuid4())
    return JSONResponse(
        {
            "success": False,
            "request_id": request_id,
            "error": {"code": exc.code, "message": exc.message},
        },
        status_code=exc.status_code,
        headers={**exc.headers, "X-Request-ID": request_id},
    )


def register(app: FastAPI) -> None:
    app.add_exception_handler(YiaError, yia_error_handler)
    app.include_router(router, prefix=settings.API_PREFIX)
