from datetime import datetime

from sqlalchemy import Select, func, or_, select

from src.application.mappers import actor
from src.utils.base_rep.base_rep import BaseRepository
from src.utils.base_rep.mappers.base import DataMapper
from src.yangi_avlod.enums import JoinRequestStatus
from src.yangi_avlod.models.join_request_model import YangiAvlodRequestORM
from src.yangi_avlod.schemas.join_request_schema import JoinRequestDTO, JoinRequestFilterDTO


class JoinRequestDataMapper(DataMapper):
    db_model = YangiAvlodRequestORM
    schema = JoinRequestDTO

    @classmethod
    def map_to_domain_entity(cls, data: YangiAvlodRequestORM) -> JoinRequestDTO:
        return JoinRequestDTO(
            id=data.id,
            full_name=data.full_name,
            birth_date=data.birth_date,
            gender=data.gender,
            phone=data.phone,
            region=data.region,
            business_name=data.business_name,
            business_role=data.business_role,
            business_role_other=data.business_role_other,
            activity_field=data.activity_field,
            product_description=data.product_description,
            business_form=data.business_form,
            business_form_other=data.business_form_other,
            about_self=data.about_self,
            language=data.language,
            status=data.status,
            note=data.note,
            updated_by=actor(data.updated_by),
            created_at=data.created_at,
            updated_at=data.updated_at,
        )


class YangiAvlodRepository(BaseRepository):
    model = YangiAvlodRequestORM
    mapper = JoinRequestDataMapper

    async def get_orm(self, request_id: int) -> YangiAvlodRequestORM | None:
        stmt = (
            select(YangiAvlodRequestORM)
            .where(YangiAvlodRequestORM.id == request_id)
            .execution_options(populate_existing=True)
        )
        return await self.session.scalar(stmt)

    async def find_recent_new(self, phone: str, since: datetime) -> YangiAvlodRequestORM | None:
        """Необработанная заявка с этого телефона за последние сутки — для защиты от дублей."""
        stmt = (
            select(YangiAvlodRequestORM)
            .where(
                YangiAvlodRequestORM.phone == phone,
                YangiAvlodRequestORM.status == JoinRequestStatus.NEW,
                YangiAvlodRequestORM.created_at >= since,
            )
            .order_by(YangiAvlodRequestORM.id.desc())
            .limit(1)
        )
        return await self.session.scalar(stmt)

    async def get_page(
        self, filters: JoinRequestFilterDTO, page: int | None, per_page: int | None
    ) -> dict:
        stmt: Select = select(YangiAvlodRequestORM)
        if filters.status:
            stmt = stmt.where(YangiAvlodRequestORM.status == filters.status)
        if filters.region:
            stmt = stmt.where(YangiAvlodRequestORM.region == filters.region)
        if filters.search:
            text = filters.search.strip()
            digits = "".join(ch for ch in text if ch.isdigit())
            conditions = [
                YangiAvlodRequestORM.full_name.ilike(f"%{text}%"),
                YangiAvlodRequestORM.business_name.ilike(f"%{text}%"),
            ]
            if digits:
                conditions.append(YangiAvlodRequestORM.phone.like(f"%{digits}%"))
            stmt = stmt.where(or_(*conditions))
        stmt = stmt.order_by(YangiAvlodRequestORM.created_at.desc(), YangiAvlodRequestORM.id.desc())
        return await self.paginate(stmt, page, per_page)

    async def count_by_status(self) -> dict[str, int]:
        stmt = select(YangiAvlodRequestORM.status, func.count()).group_by(
            YangiAvlodRequestORM.status
        )
        return {status: count for status, count in (await self.session.execute(stmt)).all()}
