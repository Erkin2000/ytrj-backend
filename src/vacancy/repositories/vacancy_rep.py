from datetime import datetime

from sqlalchemy import Select, exists, select

from src.utils.base_rep.base_rep import BaseRepository
from src.vacancy.enums import VacancyState, VacancyStatus
from src.vacancy.mappers import VacancyDataMapper
from src.vacancy.models.vacancy_model import VacancyORM, VacancyTranslationORM
from src.vacancy.schemas.vacancy_schema import VacancyFilterDTO


def published(now: datetime):
    return (VacancyORM.status == VacancyStatus.PUBLISHED) & (VacancyORM.publish_at <= now)


def active(now: datetime):
    return published(now) & (VacancyORM.expires_at > now)


def archived(now: datetime):
    return published(now) & (VacancyORM.expires_at <= now)


class VacancyRepository(BaseRepository):
    model = VacancyORM
    mapper = VacancyDataMapper

    async def get_orm(self, vacancy_id: int) -> VacancyORM | None:
        stmt = (
            select(VacancyORM)
            .where(VacancyORM.id == vacancy_id)
            .execution_options(populate_existing=True)
        )
        return await self.session.scalar(stmt)

    async def get_public(self, vacancy_id: int, now: datetime) -> VacancyORM | None:
        return await self.session.scalar(
            select(VacancyORM).where(VacancyORM.id == vacancy_id, published(now))
        )

    async def get_public_page(
        self, is_archived: bool, now: datetime, page: int | None, per_page: int | None
    ) -> dict:
        if is_archived:
            stmt = select(VacancyORM).where(archived(now)).order_by(VacancyORM.expires_at.desc())
        else:
            stmt = select(VacancyORM).where(active(now)).order_by(VacancyORM.publish_at.desc())
        stmt = stmt.order_by(VacancyORM.id.desc())
        return await self.paginate(stmt, page, per_page, mapper=VacancyDataMapper.map_to_public)

    async def get_page(
        self, filters: VacancyFilterDTO, now: datetime, page: int | None, per_page: int | None
    ) -> dict:
        stmt: Select = select(VacancyORM)
        if filters.state == VacancyState.DRAFT:
            stmt = stmt.where(VacancyORM.status == VacancyStatus.DRAFT)
        elif filters.state == VacancyState.SCHEDULED:
            stmt = stmt.where(
                VacancyORM.status == VacancyStatus.PUBLISHED, VacancyORM.publish_at > now
            )
        elif filters.state == VacancyState.ACTIVE:
            stmt = stmt.where(active(now))
        elif filters.state == VacancyState.ARCHIVED:
            stmt = stmt.where(archived(now))
        if filters.search:
            stmt = stmt.where(
                exists().where(
                    VacancyTranslationORM.vacancy_id == VacancyORM.id,
                    VacancyTranslationORM.title.ilike(f"%{filters.search}%"),
                )
            )
        stmt = stmt.order_by(
            VacancyORM.publish_at.desc().nulls_first(),
            VacancyORM.created_at.desc(),
            VacancyORM.id.desc(),
        )
        return await self.paginate(stmt, page, per_page)
