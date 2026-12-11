"""Дубликаты учёток: похожие учётки, отчёт, слияние, журнал действий с учёткой."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from src.account.models.user_audit_model import UserAuditLogORM
from src.account.schemas.identity_schema import UserMergeRequestDTO
from src.account.schemas.user_schema import CurrentUserDTO
from src.account.services.identity_match_service import IdentityMatchService
from src.account.services.user_merge_service import UserMergeService
from src.account.services.user_service import UserService
from src.common.dependencies import DBDep, require_superuser, require_user_admin
from src.common.responses.response import ResponseBuilder
from src.common.swagger.responses import COMMON_ERRORS, CONFLICT
from src.rbac.permissions import Action

router = APIRouter(prefix="/users", tags=["Пользователи"])

Superuser = Annotated[CurrentUserDTO, Depends(require_superuser)]
ReadAdmin = Annotated[CurrentUserDTO, Depends(require_user_admin(Action.READ))]
FormAdmin = Annotated[CurrentUserDTO, Depends(require_user_admin(Action.CREATE, Action.UPDATE))]


@router.get(
    "/duplicates",
    summary="Дубликаты учёток и нестыковки с кадрами и договорами",
    description=(
        "Только Super Admin. Пары учёток, похожих на одного человека (близкий ПИНФЛ, "
        "та же фамилия и имя, тот же телефон), ПИНФЛ с неверной контрольной цифрой, "
        "карточки в кадрах, чей договор оформлен на другую учётку или чей ПИНФЛ не совпадает "
        "с учёткой, и исполнители с действующим договором без доступа к своим актам."
    ),
    responses=COMMON_ERRORS,
)
async def get_duplicates(db: DBDep, actor: Superuser):
    data = await IdentityMatchService(db).duplicates_report()
    return ResponseBuilder.success(data=data, message="Duplicates report built.")


@router.get(
    "/similar",
    summary="Похожие учётки для формы (до создания или привязки)",
    description=(
        "Учётки, которые могут принадлежать тому же человеку: тот же или близкий ПИНФЛ, "
        "та же фамилия и имя, тот же телефон. `strong` — почти наверняка тот же человек. "
        "Доступно с глобальным правом `users.create` или `users.update`; админу направления — пустой список."
    ),
    responses=COMMON_ERRORS,
)
async def get_similar(
    db: DBDep,
    actor: FormAdmin,
    pinfl: str | None = None,
    full_name: str | None = None,
    phone: str | None = None,
    exclude_user_id: Annotated[int | None, Query(description="Не показывать эту учётку.")] = None,
):
    # Админ направления не видит чужие направления: подсказка только для глобальных прав.
    if not (actor.has_permission("users.create") or actor.has_permission("users.update")):
        return ResponseBuilder.success(data=[], message="Similar users retrieved.")
    data = await IdentityMatchService(db).find_similar(
        pinfl=pinfl,
        full_name=full_name,
        phone=phone,
        exclude_user_ids=[exclude_user_id] if exclude_user_id else [],
    )
    return ResponseBuilder.success(data=data, message="Similar users retrieved.")


@router.get(
    "/{user_id}/similar",
    summary="Учётки, похожие на эту",
    description="Только Super Admin: кандидаты на слияние с этой учёткой.",
    responses=COMMON_ERRORS,
)
async def get_user_similar(user_id: int, db: DBDep, actor: Superuser):
    data = await IdentityMatchService(db).similar_to_user(user_id)
    return ResponseBuilder.success(data=data, message="Similar users retrieved.")


@router.get(
    "/{user_id}/links",
    summary="Что привязано к учётке: карточка в кадрах и договоры",
    responses=COMMON_ERRORS,
)
async def get_user_links(user_id: int, db: DBDep, actor: ReadAdmin):
    await UserService(db).get_user(user_id, actor)
    data = await IdentityMatchService(db).links(user_id)
    return ResponseBuilder.success(data=data, message="User links retrieved.")


@router.post(
    "/{user_id}/merge/preview",
    summary="Предпросмотр слияния учёток",
    description=(
        "Только Super Admin. `user_id` — учётка, которая остаётся; `source_id` — дубликат. "
        "Показывает, сколько строк в каких таблицах перейдёт, какие поля скопируются, "
        "причины, по которым слить нельзя (`blockers`), и предупреждения. Ничего не меняет."
    ),
    responses=COMMON_ERRORS,
)
async def preview_merge(user_id: int, data: UserMergeRequestDTO, db: DBDep, actor: Superuser):
    result = await UserMergeService(db).preview(user_id, data.source_id)
    return ResponseBuilder.success(data=result, message="Merge preview built.")


@router.post(
    "/{user_id}/merge",
    summary="Слить дубликат в учётку",
    description=(
        "Только Super Admin. Всё, что ссылается на `source_id` (договоры, акты, карточка "
        "в кадрах, задачи, отчёты, заявки, подписи, права), переходит к `user_id` одной "
        "транзакцией; пустые поля учётки и привязка к YIA Portal берутся у дубликата; "
        "дубликат удаляется. Пишется в журнал действий с учётками."
    ),
    responses={409: CONFLICT, **COMMON_ERRORS},
)
async def merge_users(user_id: int, data: UserMergeRequestDTO, db: DBDep, actor: Superuser):
    result = await UserMergeService(db).merge(user_id, data.source_id, actor.id)
    return ResponseBuilder.success(data=result, message="Accounts merged.")


@router.get(
    "/{user_id}/audit",
    summary="Журнал действий с учёткой",
    description="Только Super Admin: создание, правка, роль, статус, удаление, слияние.",
    responses=COMMON_ERRORS,
)
async def get_user_audit(user_id: int, db: DBDep, actor: Superuser):
    rows = await db.session.scalars(
        select(UserAuditLogORM)
        .where(UserAuditLogORM.target_id == user_id)
        .order_by(UserAuditLogORM.id.desc())
        .limit(200)
    )
    actors = {}
    items = list(rows)
    actor_ids = {r.actor_id for r in items if r.actor_id}
    if actor_ids:
        from src.account.models.user_model import UserORM

        for user in await db.session.scalars(select(UserORM).where(UserORM.id.in_(actor_ids))):
            actors[user.id] = user.full_name or user.username
    data = [
        {
            "id": r.id,
            "action": r.action,
            "actor_id": r.actor_id,
            "actor_name": actors.get(r.actor_id),
            "details": r.details,
            "created_at": r.created_at,
        }
        for r in items
    ]
    return ResponseBuilder.success(data=data, message="User audit retrieved.")
