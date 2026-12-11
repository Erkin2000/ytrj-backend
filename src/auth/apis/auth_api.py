from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from src.account.schemas.user_schema import CurrentUserDTO, UserProfileUpdateDTO
from src.auth.schemas.auth_schema import (
    ChangePasswordDTO,
    EimzoLoginDTO,
    ImpersonateDTO,
    LoginDTO,
    RefreshTokenRequestDTO,
    SSOCallbackDTO,
    SSOMockLoginDTO,
    SSOSite,
)
from src.auth.services.auth_service import AuthService
from src.auth.services.eimzo_service import EimzoService
from src.auth.services.impersonation_service import ImpersonationService
from src.common.dependencies import (
    CurrentUserDep,
    DBDep,
    NotImpersonatedDep,
    require_superuser,
)
from src.common.responses.exceptions import (
    CouncilLoginViaPasswordException,
    EimzoInvalidCodeException,
    EimzoLoginNotAllowedException,
    UserBlockedException,
)
from src.common.responses.response import ResponseBuilder
from src.common.swagger.responses import COMMON_ERRORS, error_examples, success_example
from src.config import settings

router = APIRouter(prefix="/auth", tags=["Авторизация и аутентификация"])

TOKENS_EXAMPLE = success_example(
    {
        "access_token": "eyJhbGciOi...",
        "refresh_token": "eyJhbGciOi...",
        "token_type": "bearer",
        "expires_in": 3600,
    },
    message="Logged in successfully.",
)

LOGIN_EXAMPLE = success_example(
    {
        "access_token": "eyJhbGciOi...",
        "refresh_token": "eyJhbGciOi...",
        "expires_in": 3600,
    },
    message="Logged in successfully.",
)


def _client_meta(request: Request) -> tuple[str | None, str | None]:
    return request.headers.get("user-agent"), request.client.host if request.client else None


@router.post(
    "/login",
    summary="Вход по логину и паролю — сотрудники и члены Совета со входом по паролю (не заявитель)",
    responses={200: LOGIN_EXAMPLE, **COMMON_ERRORS},
)
async def login(data: LoginDTO, db: DBDep, request: Request):
    tokens = await AuthService(db).login(data, *_client_meta(request))
    return ResponseBuilder.success(data=tokens, message="Logged in successfully.")


@router.post(
    "/refresh",
    summary="Обновление пары токенов (ротация refresh-токена)",
    responses={200: TOKENS_EXAMPLE, **COMMON_ERRORS},
)
async def refresh(data: RefreshTokenRequestDTO, db: DBDep, request: Request):
    tokens = await AuthService(db).refresh_tokens(data.refresh_token, *_client_meta(request))
    return ResponseBuilder.success(data=tokens, message="Tokens refreshed.")


@router.post(
    "/logout",
    summary="Выход (отзыв refresh-токена)",
    responses={200: success_example(None, "Logged out."), **COMMON_ERRORS},
)
async def logout(data: RefreshTokenRequestDTO, db: DBDep):
    await AuthService(db).logout(data.refresh_token)
    return ResponseBuilder.success(message="Logged out.")


@router.post(
    "/logout-all",
    summary="Завершить все сессии текущего пользователя",
    responses={200: success_example(None, "All sessions closed."), **COMMON_ERRORS},
)
async def logout_all(db: DBDep, user: NotImpersonatedDep):
    await AuthService(db).logout_everywhere(user.id)
    return ResponseBuilder.success(message="All sessions closed.")


PROFILE_EXAMPLE = {
    "id": 7,
    "username": "30101900000011",
    "full_name": "Алиев Али Алиевич",
    "pinfl": "30101900000011",
    "phone": "+998901234567",
    "passport_number": "AA1234567",
    "inn": "123456789",
    "email": "aliev@example.com",
    "gender": "MALE",
    "date_of_birth": "1998-05-20",
    "status": "ACTIVE",
    "role": {
        "id": 5,
        "code": "APPLICANT",
        "translations": [
            {"language": "ru", "name": "Заявитель"},
            {"language": "uz", "name": "Ariza beruvchi"},
            {"language": "en", "name": "Applicant"},
        ],
        "is_superuser": False,
    },
    "bank": None,
    "is_superuser": False,
    "permissions": ["applications.create", "applications.read"],
    "profile_complete": True,
    "missing_fields": [],
}


@router.get(
    "/me",
    summary="Текущий пользователь: профиль, роль, права, scope",
    description=(
        "`profile_complete` / `missing_fields` показывают, какие данные заявителю нужно "
        "дополнить через `PATCH /auth/me`, прежде чем создавать заявку."
    ),
    responses={
        200: success_example(PROFILE_EXAMPLE, message="Profile retrieved."),
        **COMMON_ERRORS,
    },
)
async def me(db: DBDep, user: CurrentUserDep):
    profile = await AuthService(db).get_profile(user)
    return ResponseBuilder.success(data=profile, message="Profile retrieved.")


@router.patch(
    "/me",
    summary="Дополнить свой профиль: телефон, паспорт, ИНН, email, пол, дата рождения",
    description=(
        "YIA Portal передаёт только Ф.И.О. и ПИНФЛ — эти поля обновляются при входе "
        "и здесь не принимаются (ответ 422). Передавать можно любое подмножество полей; "
        "`null` очищает поле. Пока профиль не заполнен полностью, создать заявку нельзя."
    ),
    responses={
        200: success_example(PROFILE_EXAMPLE, message="Profile updated."),
        **COMMON_ERRORS,
    },
)
async def update_me(data: UserProfileUpdateDTO, db: DBDep, user: CurrentUserDep):
    profile = await AuthService(db).update_profile(user, data)
    return ResponseBuilder.success(data=profile, message="Profile updated.")


@router.post(
    "/change-password",
    summary="Смена собственного пароля (закрывает прежние сессии)",
    responses={200: TOKENS_EXAMPLE, **COMMON_ERRORS},
)
async def change_password(data: ChangePasswordDTO, db: DBDep, user: NotImpersonatedDep):
    tokens = await AuthService(db).change_password(user.id, data)
    return ResponseBuilder.success(data=tokens, message="Password changed.")


# ---------- вход под пользователем (Super Admin) ----------


@router.post(
    "/impersonate",
    summary="Войти под пользователем (только Super Admin)",
    description=(
        "Выдаёт пару токенов выбранного сотрудника: Super Admin видит админ-панель его "
        "глазами и действует с его правами. Нельзя войти под собой, под другим Super Admin, "
        "под заблокированным или под заявителем. Сессия живёт `IMPERSONATION_MINUTES` минут "
        "(по умолчанию 60) и записывается в журнал. `GET /auth/me` отдаёт `impersonation`."
    ),
    responses={200: LOGIN_EXAMPLE, **COMMON_ERRORS},
)
async def impersonate(
    data: ImpersonateDTO,
    db: DBDep,
    request: Request,
    admin: CurrentUserDTO = Depends(require_superuser),
):
    user_agent, ip_address = _client_meta(request)
    tokens = await ImpersonationService(db).start(admin, data, user_agent, ip_address)
    return ResponseBuilder.success(data=tokens, message="Signed in as user.")


@router.post(
    "/impersonate/stop",
    summary="Выйти из-под пользователя (завершить вход Super Admin)",
    description="Токены этой сессии сразу становятся недействительными.",
    responses={200: success_example(None, "Impersonation ended."), **COMMON_ERRORS},
)
async def stop_impersonation(db: DBDep, user: CurrentUserDep):
    await ImpersonationService(db).stop(user)
    return ResponseBuilder.success(message="Impersonation ended.")


@router.get(
    "/impersonations",
    summary="Журнал входов Super Admin под пользователями",
    description="Последние 100 записей; `user_id` — только где он вошедший или тот, под кем вошли.",
    responses={
        200: success_example(
            [
                {
                    "id": 3,
                    "admin_id": 1,
                    "admin_name": "Super Admin",
                    "target_id": 9,
                    "target_name": "Rahimova Dilnoza",
                    "reason": "Vazifalar sahifasini tekshirish",
                    "ip_address": "127.0.0.1",
                    "user_agent": "Mozilla/5.0",
                    "started_at": "2026-12-09T07:00:00Z",
                    "expires_at": "2026-12-09T08:00:00Z",
                    "ended_at": None,
                    "active": True,
                }
            ],
            "Impersonations retrieved.",
        ),
        **COMMON_ERRORS,
    },
)
async def impersonations(
    db: DBDep,
    admin: CurrentUserDTO = Depends(require_superuser),
    user_id: int | None = None,
):
    data = await ImpersonationService(db).journal(user_id)
    return ResponseBuilder.success(data=data, message="Impersonations retrieved.")


# ---------- YIA Portal SSO ----------

SITE_PARAM_DESCRIPTION = (
    "Сайт, с которого начат вход: `yoshlarfondi` — основной (`SSO_CLIENT_ID`, "
    "`SSO_REDIRECT_URI`), `admin` — админка (`SSO_CLIENT_ID_ADMIN`, `SSO_REDIRECT_URI_ADMIN`). "
    "Сайт подписывается в `state`: `POST /auth/sso/callback` меняет `code` тем же клиентом "
    "портала, а `/redirect/from-backend` возвращает браузер на фронт этого сайта."
)


@router.get(
    "/sso/authorize",
    summary="YIA SSO: ссылка на страницу входа портала и подписанный state",
    description=(
        "Фронтенд сохраняет `state` (sessionStorage) и перенаправляет браузер на "
        "`authorize_url`. Портал вернёт пользователя на `SSO_REDIRECT_URI` с `code` и `state`."
    ),
    responses={
        200: success_example(
            {
                "authorize_url": (
                    "https://api.e-yoshlar.uz/api/v1/users/auth/sso/authorize/"
                    "?client_id=...&redirect_uri=...&state=..."
                ),
                "state": "ImFiYyI.aBcD...",
            },
            message="Authorize URL generated.",
        ),
        **COMMON_ERRORS,
    },
)
async def sso_authorize(
    db: DBDep,
    site: Annotated[SSOSite, Query(description=SITE_PARAM_DESCRIPTION)] = SSOSite.MAIN,
):
    data = AuthService(db).sso_authorize(site)
    return ResponseBuilder.success(data=data, message="Authorize URL generated.")


@router.post(
    "/sso/callback",
    summary="YIA SSO (все роли): обмен code на токены",
    description=(
        "Фронтенд передаёт сюда `code`, `state` и `error` из query-параметров redirect_uri. "
        "`code` одноразовый и живёт 60 секунд — вызывать сразу после редиректа. "
        "Заявитель создаётся при первом входе; сотрудник (Фонд, банк, Совет) должен быть "
        "заранее заведён Super Admin с его ПИНФЛ."
    ),
    responses={200: LOGIN_EXAMPLE, **COMMON_ERRORS},
)
async def sso_callback(data: SSOCallbackDTO, db: DBDep, request: Request):
    tokens = await AuthService(db).sso_callback(data, *_client_meta(request))
    return ResponseBuilder.success(data=tokens, message="Logged in via YIA Portal.")


if settings.SSO_MOCK:

    @router.post(
        "/sso/mock-login",
        summary="YIA SSO (тест): вход с ручными данными — при SSO_MOCK=True",
        description=(
            "Как `POST /auth/sso/callback`, но профиль портала задаётся вручную. "
            "ПИНФЛ сотрудника, заведённого Super Admin, входит под его учётной записью."
        ),
        responses={200: LOGIN_EXAMPLE, **COMMON_ERRORS},
    )
    async def sso_mock_login(data: SSOMockLoginDTO, db: DBDep, request: Request):
        tokens = await AuthService(db).sso_mock_login(data, *_client_meta(request))
        return ResponseBuilder.success(data=tokens, message="Logged in via mock YIA SSO.")


# ---------- E-IMZO (вход члена Совета) ----------


@router.get(
    "/eimzo/config",
    summary="E-IMZO: параметры страницы-моста для фронтенда",
    description=(
        "Фронтенд открывает `bridge_url?client_id=…&origin=…&state=…` во всплывающем окне "
        "(`window.open`, без `noopener`), ждёт `postMessage` только от `bridge_origin` и "
        "передаёт полученный `code` в `POST /auth/eimzo/login` или в подписание бюллетеня. "
        "При `mock=true` вместо моста используется code `mock-<ПИНФЛ>`."
    ),
    responses={
        200: success_example(
            {
                "bridge_url": "https://e-yoshlar.uz/eimzo-bridge",
                "bridge_origin": "https://e-yoshlar.uz",
                "client_id": "yoshlarfondi",
                "mock": False,
            },
            message="E-IMZO config retrieved.",
        ),
    },
)
async def eimzo_config():
    return ResponseBuilder.success(data=EimzoService.config(), message="E-IMZO config retrieved.")


@router.post(
    "/eimzo/login",
    summary="E-IMZO: вход члена Совета ключом ЭЦП (обмен code на токены)",
    description=(
        "Для членов Совета с `council_login_method=EIMZO`: вход по паролю для них закрыт "
        "(403 `council_login_via_eimzo`). Если Super Admin выбрал `PASSWORD`, вход только через "
        "`POST /auth/login`, а здесь — 403 `council_login_via_password`. Через YIA Portal члены "
        "Совета не входят. Пользователь ищется по ПИНФЛ сертификата и должен быть заранее "
        "заведён Super Admin с ролью «Член Совета»."
    ),
    responses={
        200: LOGIN_EXAMPLE,
        **COMMON_ERRORS,
        400: error_examples(EimzoInvalidCodeException),
        403: error_examples(
            EimzoLoginNotAllowedException, CouncilLoginViaPasswordException, UserBlockedException
        ),
    },
)
async def eimzo_login(data: EimzoLoginDTO, db: DBDep, request: Request):
    tokens = await AuthService(db).eimzo_login(data.code, *_client_meta(request))
    return ResponseBuilder.success(data=tokens, message="Logged in via E-IMZO.")
