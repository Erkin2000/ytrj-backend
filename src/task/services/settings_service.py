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
        ids = settings.reports.exempt_user_ids
        users = (
            list(await session.scalars(select(UserORM).where(UserORM.id.in_(ids)))) if ids else []
        )
        editor = (
            await session.get(UserORM, row.updated_by_id) if row and row.updated_by_id else None
        )
        return TaskSettingsViewDTO(
            **settings.model_dump(),
            exempt_users=[actor(u) for u in sorted(users, key=lambda u: u.full_name or u.username)],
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
