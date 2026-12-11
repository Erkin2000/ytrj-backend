"""Слияние двух учёток одного человека (Super Admin).

Всё, что ссылается на дубликат (договоры, акты, карточка в кадрах, задачи, отчёты,
заявки, подписи…), переходит к сохраняемой учётке одной транзакцией, затем дубликат
удаляется. Таблицы не перечисляются вручную: обходятся все внешние ключи на users.id,
поэтому новые модули подхватываются сами.
"""

from dataclasses import dataclass, field

from sqlalchemy import Column, Table, and_, delete, exists, func, inspect, select, update

import src.models  # noqa: F401  — все модели в реестре, чтобы обойти их внешние ключи
from src.account.models.user_audit_model import UserAuditAction, UserAuditLogORM
from src.account.models.user_model import UserORM
from src.account.models.user_permission_model import UserPermissionORM
from src.account.schemas.identity_schema import (
    MergeTableDTO,
    UserMergePreviewDTO,
    UserMergeResultDTO,
)
from src.account.services.identity_match_service import IdentityMatchService
from src.common.responses.exceptions import UserMergeBlockedException, UserNotFoundException
from src.database import Base
from src.hr.models.hr_model import HrEmployeeORM
from src.rbac.access import role_ceiling, uses_personal_permissions
from src.rbac.models.permission_model import PermissionORM
from src.task import config as task_config
from src.task.models.task_model import TaskSettingsORM
from src.utils.base_service import BaseService

# Поля учётки, которые переходят от дубликата, если у сохраняемой они пустые.
COPY_FIELDS = (
    "full_name",
    "phone",
    "email",
    "gender",
    "date_of_birth",
    "passport_number",
    "inn",
    "organization",
    "region",
)

# Коды причин и предупреждений: тексты — в админке.
BLOCK_SAME_USER = "same_user"
BLOCK_SUPERUSER = "superuser"
BLOCK_BOTH_CARDS = "both_have_hr_cards"
BLOCK_CARD_PINFL_TAKEN = "card_pinfl_taken"
BLOCK_UNIQUE = "unique_conflict"
WARN_ROLE = "role_differs"
WARN_PASSWORD = "password_not_copied"
WARN_SOURCE_RECENT = "source_logged_in_later"
WARN_SOURCE_PINFL = "source_pinfl_dropped"

# Сессии дубликата не переносятся: после слияния он должен войти заново.
SKIP_TABLES = {"refresh_tokens"}


def user_fk_columns() -> list[tuple[Table, Column]]:
    users = Base.metadata.tables["users"]
    found = []
    for table in Base.metadata.sorted_tables:
        for fk in table.foreign_keys:
            if fk.column.table is users and fk.column.name == "id":
                found.append((table, fk.parent))
    return found


def unique_groups(table: Table, column: Column) -> list[tuple[Column, ...]]:
    """Наборы колонок с уникальностью, в которые входит колонка (PK, UNIQUE, unique-индексы)."""
    groups: list[tuple[Column, ...]] = []
    if column.unique:
        groups.append((column,))
    for constraint in table.constraints:
        cols = tuple(constraint.columns) if hasattr(constraint, "columns") else ()
        is_unique = constraint.__class__.__name__ in ("UniqueConstraint", "PrimaryKeyConstraint")
        if is_unique and column in cols:
            groups.append(cols)
    for index in table.indexes:
        if index.unique and column in index.columns:
            groups.append(tuple(index.columns))
    unique: list[tuple[Column, ...]] = []
    for group in groups:
        if set(group) not in [set(g) for g in unique]:
            unique.append(group)
    return unique


@dataclass
class _Plan:
    tables: list[MergeTableDTO] = field(default_factory=list)
    # (table, column, колонки уникальности без column) — строки дубликата удалить до переноса.
    drops: list[tuple[Table, Column, tuple[Column, ...]]] = field(default_factory=list)
    moves: list[tuple[Table, Column]] = field(default_factory=list)
    blockers: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    copied_fields: list[str] = field(default_factory=list)


class UserMergeService(BaseService):
    async def _users(self, keep_id: int, source_id: int) -> tuple[UserORM, UserORM]:
        keep = await self.db.user.get_orm_by_id(keep_id)
        source = await self.db.user.get_orm_by_id(source_id)
        if keep is None or source is None:
            raise UserNotFoundException()
        return keep, source

    async def _db_columns(self) -> dict[str, set[str]]:
        """Таблицы и колонки, которые реально есть в БД: схема может отставать от моделей
        (таблица модуля, чья миграция не применилась), и запрос к ней уронил бы слияние."""

        def read(session) -> dict[str, set[str]]:
            inspector = inspect(session.connection())
            return {
                name: {c["name"] for c in inspector.get_columns(name)}
                for name in inspector.get_table_names()
            }

        return await self.db.session.run_sync(read)

    async def _count(self, stmt) -> int:
        return int(await self.db.session.scalar(stmt) or 0)

    async def _plan(self, keep: UserORM, source: UserORM) -> _Plan:
        plan = _Plan()
        if keep.id == source.id:
            plan.blockers.append(BLOCK_SAME_USER)
            return plan
        for user in (keep, source):
            if user.role is not None and user.role.is_superuser:
                plan.blockers.append(BLOCK_SUPERUSER)
                return plan

        existing = await self._db_columns()
        for table, column in user_fk_columns():
            if table.name in SKIP_TABLES or column.name not in existing.get(table.name, ()):
                continue
            rows = await self._count(
                select(func.count()).select_from(table).where(column == source.id)
            )
            if not rows:
                continue
            dropped = 0
            for group in unique_groups(table, column):
                if any(c.name not in existing[table.name] for c in group):
                    continue
                others = tuple(c for c in group if c is not column)
                if not others:
                    keep_has = await self._count(
                        select(func.count()).select_from(table).where(column == keep.id)
                    )
                    if keep_has:
                        if table.name == HrEmployeeORM.__tablename__:
                            plan.blockers.append(BLOCK_BOTH_CARDS)
                        else:
                            plan.blockers.append(f"{BLOCK_UNIQUE}:{table.name}.{column.name}")
                    continue
                twin = table.alias("twin")
                clash = exists().where(
                    and_(
                        twin.c[column.name] == keep.id,
                        *[twin.c[c.name] == table.c[c.name] for c in others],
                    )
                )
                count = await self._count(
                    select(func.count()).select_from(table).where(column == source.id, clash)
                )
                if count:
                    plan.drops.append((table, column, others))
                    dropped = max(dropped, count)
            plan.moves.append((table, column))
            plan.tables.append(
                MergeTableDTO(
                    table=table.name, column=column.name, rows=rows - dropped, dropped=dropped
                )
            )

        # Карточка дубликата получает ПИНФЛ сохраняемой учётки: он не должен быть занят.
        source_card = await self.db.hr_employee.get_by_user(source.id)
        keep_pinfl = keep.pinfl or source.pinfl
        if source_card is not None and keep_pinfl and source_card.pinfl != keep_pinfl:
            other = await self.db.hr_employee.get_by_pinfl(keep_pinfl)
            if other is not None and other.id != source_card.id:
                plan.blockers.append(BLOCK_CARD_PINFL_TAKEN)

        plan.copied_fields = [
            name
            for name in COPY_FIELDS
            if getattr(keep, name) in (None, "") and getattr(source, name) not in (None, "")
        ]
        if source.sso_sub and not keep.sso_sub:
            plan.copied_fields.append("sso_sub")
        if source.pinfl and not keep.pinfl:
            plan.copied_fields.append("pinfl")
        if keep.role_id != source.role_id:
            plan.warnings.append(WARN_ROLE)
        if source.hashed_password and not keep.hashed_password:
            plan.warnings.append(WARN_PASSWORD)
        if source.last_login_at and (
            keep.last_login_at is None or source.last_login_at > keep.last_login_at
        ):
            plan.warnings.append(WARN_SOURCE_RECENT)
        if source.pinfl and keep.pinfl and source.pinfl != keep.pinfl:
            plan.warnings.append(WARN_SOURCE_PINFL)
        return plan

    async def preview(self, keep_id: int, source_id: int) -> UserMergePreviewDTO:
        keep, source = await self._users(keep_id, source_id)
        plan = await self._plan(keep, source)
        identities = IdentityMatchService(self.db)
        return UserMergePreviewDTO(
            keep=await identities.identity(keep),
            source=await identities.identity(source),
            tables=plan.tables,
            copied_fields=plan.copied_fields,
            blockers=plan.blockers,
            warnings=plan.warnings,
        )

    async def merge(self, keep_id: int, source_id: int, actor_id: int) -> UserMergeResultDTO:
        keep, source = await self._users(keep_id, source_id)
        plan = await self._plan(keep, source)
        if plan.blockers:
            raise UserMergeBlockedException(
                "The accounts cannot be merged: " + ", ".join(plan.blockers)
            )
        session = self.db.session
        source_snapshot = {
            "source_id": source.id,
            "source_username": source.username,
            "source_pinfl": source.pinfl,
            "source_role": source.role.code if source.role else None,
        }

        # 1. Строки дубликата, которые столкнулись бы с уникальностью, — удалить.
        for table, column, others in plan.drops:
            twin = table.alias("twin")
            clash = exists().where(
                and_(
                    twin.c[column.name] == keep.id,
                    *[twin.c[c.name] == table.c[c.name] for c in others],
                )
            )
            await session.execute(delete(table).where(column == source.id, clash))

        # 2. Всё остальное — на сохраняемую учётку.
        for table, column in plan.moves:
            await session.execute(
                update(table).where(column == source.id).values({column: keep.id})
            )

        # 3. Идентификаторы в настройках задач (JSON).
        task_settings = await self._merge_task_settings(source.id, keep.id)

        # 4. Поля учётки и привязка к YIA Portal.
        # sso_sub и ПИНФЛ уникальны: сначала снять их с дубликата.
        values = {name: getattr(source, name) for name in plan.copied_fields}
        await session.execute(
            update(UserORM).where(UserORM.id == source.id).values(sso_sub=None, pinfl=None)
        )
        await session.flush()
        if values:
            await session.execute(update(UserORM).where(UserORM.id == keep.id).values(**values))

        # 5. Карточка в кадрах — с ПИНФЛ учётки.
        keep_pinfl = values.get("pinfl") or keep.pinfl
        card = await session.scalar(select(HrEmployeeORM).where(HrEmployeeORM.user_id == keep.id))
        if card is not None and keep_pinfl and card.pinfl != keep_pinfl:
            card.pinfl = keep_pinfl

        # 6. Права: объединение, но в пределах роли сохраняемой учётки.
        await self._cap_permissions(keep.id)

        # 7. Дубликат удалить (его сессии уйдут каскадом) и записать в журнал.
        await session.execute(delete(UserORM).where(UserORM.id == source.id))
        tables = [t.model_dump() for t in plan.tables]
        session.add_all(
            [
                UserAuditLogORM(
                    actor_id=actor_id,
                    target_id=keep.id,
                    target_username=keep.username,
                    action=UserAuditAction.MERGE,
                    details={**source_snapshot, "tables": tables, "copied": plan.copied_fields},
                ),
                UserAuditLogORM(
                    actor_id=actor_id,
                    target_id=source.id,
                    target_username=source_snapshot["source_username"],
                    action=UserAuditAction.MERGE,
                    details={"merged_into": keep.id, "merged_into_username": keep.username},
                ),
            ]
        )
        await self.db.commit()
        if task_settings is not None:
            task_config.use(task_settings)

        session.expire_all()
        keep = await self.db.user.get_orm_by_id(keep_id)
        return UserMergeResultDTO(
            keep=await IdentityMatchService(self.db).identity(keep),
            tables=plan.tables,
            copied_fields=plan.copied_fields,
        )

    async def _merge_task_settings(self, source_id: int, keep_id: int):
        if "task_settings" not in await self._db_columns():
            return None
        row = await self.db.session.get(TaskSettingsORM, task_config.SETTINGS_ID)
        if row is None or not row.data:
            return None
        settings = task_config.parse(row.data)

        def swap(ids: list[int]) -> list[int]:
            out: list[int] = []
            for user_id in ids:
                new = keep_id if user_id == source_id else user_id
                if new not in out:
                    out.append(new)
            return out

        reports, tasks = settings.reports, settings.tasks
        if source_id not in reports.exempt_user_ids and source_id not in tasks.head_user_ids:
            return None
        reports.exempt_user_ids = swap(reports.exempt_user_ids)
        tasks.head_user_ids = swap(tasks.head_user_ids)
        row.data = settings.model_dump(mode="json")
        return settings

    async def _cap_permissions(self, user_id: int) -> None:
        user = await self.db.session.get(UserORM, user_id, populate_existing=True)
        role = user.role
        if not uses_personal_permissions(role):
            await self.db.session.execute(
                delete(UserPermissionORM).where(UserPermissionORM.user_id == user_id)
            )
            return
        allowed = role_ceiling(role)
        outside = select(PermissionORM.id).where(PermissionORM.code.not_in(allowed or {""}))
        await self.db.session.execute(
            delete(UserPermissionORM).where(
                UserPermissionORM.user_id == user_id,
                UserPermissionORM.permission_id.in_(outside),
            )
        )
