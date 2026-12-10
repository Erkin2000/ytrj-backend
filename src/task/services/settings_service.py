"""Настройки модуля задач: просмотр — любой сотрудник, изменение — task_settings.update."""

from sqlalchemy import select

from src.account.models.user_model import UserORM
from src.account.schemas.user_schema import CurrentUserDTO
from src.application.mappers import actor
from src.common.responses.exceptions import PermissionDeniedException
from src.task import config
from src.task.models.task_model import TaskSettingsORM
from src.task.schemas.settings_schema import TaskSettingsDTO, TaskSettingsViewDTO
from src.task.services.common import ensure_staff
from src.utils.base_service import BaseService

UPDATE_PERMISSION = "task_settings.update"


class TaskSettingsService(BaseService):
    async def _view(self) -> TaskSettingsViewDTO:
        session = self.db.session
        row = await session.get(TaskSettingsORM, config.SETTINGS_ID, populate_existing=True)
        settings = config.parse(row.data if row else None)
        config.use(settings)
        ids = set(settings.reports.exempt_user_ids) | set(settings.tasks.head_user_ids)
        found = (
            {u.id: u for u in await session.scalars(select(UserORM).where(UserORM.id.in_(ids)))}
            if ids
            else {}
        )

        def actors(user_ids: list[int]):
            rows = [found[i] for i in user_ids if i in found]
            return [actor(u) for u in sorted(rows, key=lambda u: u.full_name or u.username)]

        editor = (
            await session.get(UserORM, row.updated_by_id) if row and row.updated_by_id else None
        )
        return TaskSettingsViewDTO(
            **settings.model_dump(),
            exempt_users=actors(settings.reports.exempt_user_ids),
            head_users=actors(settings.tasks.head_user_ids),
            updated_at=row.updated_at if row else None,
            updated_by=actor(editor),
        )

    async def get(self, user: CurrentUserDTO) -> TaskSettingsViewDTO:
        ensure_staff(user)
        return await self._view()

    async def update(self, user: CurrentUserDTO, data: TaskSettingsDTO) -> TaskSettingsViewDTO:
        if not user.has_permission(UPDATE_PERMISSION):
            raise PermissionDeniedException()
        row = await self.db.session.get(TaskSettingsORM, config.SETTINGS_ID)
        if row is None:
            row = TaskSettingsORM(id=config.SETTINGS_ID)
            self.db.session.add(row)
        row.data = data.model_dump(mode="json")
        row.updated_by_id = user.id
        await self.db.commit()
        return await self._view()

    async def reset(self, user: CurrentUserDTO) -> TaskSettingsViewDTO:
        return await self.update(user, TaskSettingsDTO())
