from typing import Annotated

from fastapi import Depends, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from src.account.schemas.user_schema import CurrentUserDTO
from src.auth.services.impersonation_service import ImpersonationService
from src.auth.services.token_service import TokenService
from src.common.responses.exceptions import (
    ImpersonationEndedException,
    ImpersonationForbiddenException,
    NotAuthenticatedException,
    PermissionDeniedException,
    UserBlockedException,
)
from src.database import async_session_maker
from src.rbac.permissions import Action, Module, permission_code
from src.utils.db_manager import DBManager


class PaginationParams(BaseModel):
    page: Annotated[int, Query(1, ge=1)]
    per_page: Annotated[int | None, Query(None, ge=1, le=100)]


PaginationDep = Annotated[PaginationParams, Depends()]


async def get_db():
    async with DBManager(session_factory=async_session_maker) as db:
        yield db


DBDep = Annotated[DBManager, Depends(get_db)]


security = HTTPBearer(auto_error=False)


async def get_current_user(
    db: DBDep,
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
) -> CurrentUserDTO:
    """Проверяет access-токен и возвращает пользователя с ролью, правами
    и scope (банк). Заблокированный пользователь не допускается."""
    if credentials is None:
        raise NotAuthenticatedException()

    payload = TokenService().decode_access_token(credentials.credentials)

    user = await db.user.get_access(int(payload["sub"]))

    if user is None:
        raise NotAuthenticatedException()

    if not user.is_active:
        raise UserBlockedException()

    if payload.get("imp") is not None:
        # Вход Super Admin под пользователем: сессия должна быть жива, а вошедший —
        # всё ещё активным Super Admin. Иначе токен недействителен сразу, не дожидаясь срока.
        session = await ImpersonationService(db).active_session(int(payload["imp"]), user.id)
        if session is None:
            raise ImpersonationEndedException()
        user.impersonation_id = session.id
        user.impersonator_id = session.admin_id
        user.impersonator_name = session.admin_name
        user.impersonation_expires_at = session.expires_at

    return user


CurrentUserDep = Annotated[CurrentUserDTO, Depends(get_current_user)]


def require_permission(module: Module, action: Action):
    """Зависимость для роутера/эндпоинта: пускает суперпользователя
    или роль с правом "<module>.<action>"."""

    code = permission_code(module, action)

    async def check_permission(user: CurrentUserDep) -> CurrentUserDTO:
        if not user.has_permission(code):
            raise PermissionDeniedException()
        return user

    return check_permission


async def forbid_impersonation(user: CurrentUserDep) -> CurrentUserDTO:
    """Действия только «от себя»: при входе Super Admin под пользователем запрещены
    (смена пароля, закрытие всех сессий, новый вход под другим)."""
    if user.is_impersonated:
        raise ImpersonationForbiddenException()
    return user


NotImpersonatedDep = Annotated[CurrentUserDTO, Depends(forbid_impersonation)]


async def require_superuser(user: CurrentUserDep) -> CurrentUserDTO:
    """Только суперпользователь (Super Admin)."""
    if not user.is_superuser:
        raise PermissionDeniedException()
    return user


def require_any_permission(*codes: str):
    """Пускает, если у пользователя есть хотя бы одно из перечисленных прав."""

    async def check_permission(user: CurrentUserDep) -> CurrentUserDTO:
        if not any(user.has_permission(code) for code in codes):
            raise PermissionDeniedException()
        return user

    return check_permission


def require_user_admin(*actions: Action):
    """Управление пользователями: одно из прав users.<action> (глобально) или флаг
    админа направления. Границы направления проверяет UserService."""

    codes = [permission_code(Module.USERS, action) for action in actions]

    async def check_permission(user: CurrentUserDep) -> CurrentUserDTO:
        if not (any(user.has_permission(c) for c in codes) or user.is_direction_admin):
            raise PermissionDeniedException()
        return user

    return check_permission
