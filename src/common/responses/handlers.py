import logging
import re
import traceback

from fastapi import FastAPI, Request
from sqlalchemy.exc import IntegrityError

from src.common.responses import exceptions as exc_types
from src.common.responses.exceptions import ApiException
from src.common.responses.response import ResponseBuilder
from src.config import settings

logger = logging.getLogger(__name__)


def _add_cors_headers(request: Request, response):
    """Ответ на 500 формируется во внешнем ServerErrorMiddleware выше
    CORSMiddleware, поэтому CORS-заголовки проставляем сами."""
    origin = request.headers.get("origin")
    if origin:
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Vary"] = "Origin"
    return response


async def api_exception_handler(request: Request, exc: ApiException):
    # errors: незаполненные поля (заявка, профиль) либо поле, к которому
    # относится ошибка (bank_id, company, founders, file) — для подсветки на фронтенде.
    return ResponseBuilder.error(
        message=exc.message,
        status_code=exc.status_code,
        errors=exc.to_errors(),
        code=exc.code,
    )


async def unhandled_exception_handler(request: Request, exc: Exception):
    # Трейс всегда пишем в лог сервера — наружу он не уходит.
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)

    if settings.DEBUG_ERRORS:
        response = ResponseBuilder.error(
            message=f"{type(exc).__name__}: {exc}",
            status_code=500,
            errors=traceback.format_exception(type(exc), exc, exc.__traceback__),
            code="internal_error",
        )
    else:
        response = ResponseBuilder.error(
            message="Internal server error",
            status_code=500,
            code="internal_error",
        )

    return _add_cors_headers(request, response)


# Уникальность, нарушенная в обход проверок сервисов (гонка двух запросов, вход через портал
# с ПИНФЛ, который уже занят другой учёткой): понятный 409 вместо 500.
UNIQUE_ERRORS: dict[str, type[ApiException]] = {
    "uq_users_pinfl": exc_types.PinflAlreadyExistsException,
    "uq_users_username": exc_types.UsernameAlreadyExistsException,
    "uq_hr_employees_pinfl": exc_types.HrEmployeePinflTakenException,
    "uq_hr_employees_user_id": exc_types.HrEmployeeUserTakenException,
    "uq_contracts_number": exc_types.ContractNumberTakenException,
}
_CONSTRAINT = re.compile(r'constraint "([^"]+)"')


class IntegrityConflictException(exc_types.ConflictException):
    message = "The data conflicts with existing records"


def constraint_name(exc: IntegrityError) -> str | None:
    for source in (exc.orig, getattr(exc.orig, "__cause__", None)):
        name = getattr(source, "constraint_name", None)
        if name:
            return name
    match = _CONSTRAINT.search(str(exc.orig))
    return match.group(1) if match else None


async def integrity_error_handler(request: Request, exc: IntegrityError):
    name = constraint_name(exc)
    logger.warning("Integrity error on %s %s: %s", request.method, request.url.path, name)
    error_type = UNIQUE_ERRORS.get(name or "", IntegrityConflictException)
    return _add_cors_headers(request, await api_exception_handler(request, error_type()))


def register_exception_handlers(app: FastAPI):
    app.add_exception_handler(ApiException, api_exception_handler)
    app.add_exception_handler(IntegrityError, integrity_error_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)
