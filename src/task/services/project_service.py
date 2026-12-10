"""Проекты задач: группировка на доске и в списке. Видят все сотрудники, ведут — с tasks.create."""

from sqlalchemy import func, select

from src.account.schemas.user_schema import CurrentUserDTO
from src.common.responses.exceptions import PermissionDeniedException, TaskProjectNotFoundException
from src.task.enums import OPEN_STATUSES
from src.task.models.task_model import TaskORM, TaskProjectORM
from src.task.schemas.task_schema import (
    TaskProjectCreateDTO,
    TaskProjectDTO,
    TaskProjectUpdateDTO,
)
from src.task.services.common import ensure_staff
from src.utils.base_service import BaseService


class TaskProjectService(BaseService):
    def _require_manage(self, user: CurrentUserDTO) -> None:
        ensure_staff(user)
        if not (user.has_permission("tasks.create") or user.has_permission("tasks.update")):
            raise PermissionDeniedException()

    async def get_list(self, user: CurrentUserDTO, include_archived: bool) -> list[TaskProjectDTO]:
        ensure_staff(user)
        open_tasks = (
            select(func.count(TaskORM.id))
            .where(
                TaskORM.project_id == TaskProjectORM.id,
                TaskORM.status.in_([s.value for s in OPEN_STATUSES]),
            )
            .scalar_subquery()
        )
        stmt = select(TaskProjectORM, open_tasks).order_by(
            TaskProjectORM.archived, TaskProjectORM.name
        )
        if not include_archived:
            stmt = stmt.where(TaskProjectORM.archived.is_(False))
        rows = await self.db.session.execute(stmt)
        return [self._dto(project, count or 0) for project, count in rows]

    @staticmethod
    def _dto(project: TaskProjectORM, open_tasks: int) -> TaskProjectDTO:
        return TaskProjectDTO(
            id=project.id,
            name=project.name,
            color=project.color,
            description=project.description,
            archived=project.archived,
            open_tasks=open_tasks,
            created_at=project.created_at,
        )

    async def create(self, user: CurrentUserDTO, data: TaskProjectCreateDTO) -> TaskProjectDTO:
        self._require_manage(user)
        project = TaskProjectORM(
            name=data.name,
            description=data.description or None,
            color=data.color,
            created_by_id=user.id,
        )
        self.db.session.add(project)
        await self.db.commit()
        await self.db.session.refresh(project)
        return self._dto(project, 0)

    async def update(
        self, user: CurrentUserDTO, project_id: int, data: TaskProjectUpdateDTO
    ) -> TaskProjectDTO:
        self._require_manage(user)
        project = await self.db.session.get(TaskProjectORM, project_id)
        if project is None:
            raise TaskProjectNotFoundException()
        for name in data.model_fields_set:
            value = getattr(data, name)
            if value is not None or name == "description":
                setattr(project, name, value)
        await self.db.commit()
        await self.db.session.refresh(project)
        projects = await self.get_list(user, include_archived=True)
        return next(p for p in projects if p.id == project_id)
