"""Уведомления в админке: список, счётчик непрочитанных, отметка прочитанным."""

from sqlalchemy import func, select, update

from src.account.schemas.user_schema import CurrentUserDTO
from src.common.responses.exceptions import NotificationNotFoundException
from src.task.models.task_model import NotificationORM
from src.task.schemas.task_schema import NotificationDTO, NotificationFilterDTO
from src.task.services.common import utcnow
from src.utils.base_service import BaseService


def notification_dto(row: NotificationORM) -> NotificationDTO:
    return NotificationDTO(
        id=row.id,
        type=row.type,
        params=row.params or {},
        link=row.link,
        read=row.read_at is not None,
        created_at=row.created_at,
    )


class NotificationService(BaseService):
    async def get_page(
        self,
        user: CurrentUserDTO,
        filters: NotificationFilterDTO,
        page: int | None,
        per_page: int | None,
    ) -> dict:
        stmt = select(NotificationORM).where(NotificationORM.user_id == user.id)
        if filters.unread:
            stmt = stmt.where(NotificationORM.read_at.is_(None))
        total = (
            await self.db.session.scalar(
                select(func.count()).select_from(stmt.order_by(None).subquery())
            )
            or 0
        )
        stmt = stmt.order_by(NotificationORM.id.desc())
        if page and per_page:
            stmt = stmt.offset((page - 1) * per_page).limit(per_page)
        items = [notification_dto(n) for n in await self.db.session.scalars(stmt)]
        return {
            "items": items,
            "pagination": {
                "page": page or 1,
                "per_page": per_page or total,
                "total": total,
                "pages": -(-total // per_page) if per_page else 1,
            },
        }

    async def unread_count(self, user: CurrentUserDTO) -> int:
        return (
            await self.db.session.scalar(
                select(func.count(NotificationORM.id)).where(
                    NotificationORM.user_id == user.id, NotificationORM.read_at.is_(None)
                )
            )
            or 0
        )

    async def mark_read(self, user: CurrentUserDTO, notification_id: int) -> None:
        row = await self.db.session.get(NotificationORM, notification_id)
        if row is None or row.user_id != user.id:
            raise NotificationNotFoundException()
        if row.read_at is None:
            row.read_at = utcnow()
            await self.db.commit()

    async def mark_all_read(self, user: CurrentUserDTO) -> int:
        result = await self.db.session.execute(
            update(NotificationORM)
            .where(NotificationORM.user_id == user.id, NotificationORM.read_at.is_(None))
            .values(read_at=utcnow())
        )
        await self.db.commit()
        return result.rowcount or 0
