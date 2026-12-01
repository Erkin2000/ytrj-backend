from sqlalchemy import Select, func, or_, select

from src.hr.enums import EmployeeKind, EmployeeStatus
from src.hr.mappers import (
    HrAuditLogMapper,
    HrDepartmentMapper,
    HrEmployeeFileMapper,
    HrEmployeeMapper,
    HrPositionMapper,
)
from src.hr.models.hr_model import (
    HrAuditLogORM,
    HrDepartmentORM,
    HrEmployeeFileORM,
    HrEmployeeORM,
    HrPositionORM,
)
from src.utils.base_rep.base_rep import BaseRepository


class HrDepartmentRepository(BaseRepository):
    model = HrDepartmentORM
    mapper = HrDepartmentMapper

    async def get_orm(self, department_id: int) -> HrDepartmentORM | None:
        return await self.session.get(HrDepartmentORM, department_id)

    async def get_list_with_counts(self) -> list[tuple[HrDepartmentORM, int]]:
        counts = (
            select(HrEmployeeORM.department_id, func.count().label("n"))
            .where(HrEmployeeORM.status != EmployeeStatus.DISMISSED)
            .group_by(HrEmployeeORM.department_id)
            .subquery()
        )
        stmt = (
            select(HrDepartmentORM, func.coalesce(counts.c.n, 0))
            .outerjoin(counts, counts.c.department_id == HrDepartmentORM.id)
            .order_by(HrDepartmentORM.sort_order, HrDepartmentORM.name)
        )
        return [(d, int(n)) for d, n in (await self.session.execute(stmt)).all()]

    async def parent_map(self) -> dict[int, int | None]:
        rows = await self.session.execute(select(HrDepartmentORM.id, HrDepartmentORM.parent_id))
        return {i: p for i, p in rows.all()}

    async def in_use(self, department_id: int) -> bool:
        for model, column in (
            (HrEmployeeORM, HrEmployeeORM.department_id),
            (HrPositionORM, HrPositionORM.department_id),
            (HrDepartmentORM, HrDepartmentORM.parent_id),
        ):
            stmt = select(func.count()).select_from(model).where(column == department_id)
            if await self.session.scalar(stmt):
                return True
        return False


class HrPositionRepository(BaseRepository):
    model = HrPositionORM
    mapper = HrPositionMapper

    async def get_orm(self, position_id: int) -> HrPositionORM | None:
        return await self.session.get(HrPositionORM, position_id)

    async def get_list(self, department_id: int | None = None) -> list[HrPositionORM]:
        stmt = select(HrPositionORM).order_by(HrPositionORM.name)
        if department_id is not None:
            stmt = stmt.where(HrPositionORM.department_id == department_id)
        return list((await self.session.scalars(stmt)).all())

    async def in_use(self, position_id: int) -> bool:
        stmt = (
            select(func.count())
            .select_from(HrEmployeeORM)
            .where(HrEmployeeORM.position_id == position_id)
        )
        return bool(await self.session.scalar(stmt))


class HrEmployeeRepository(BaseRepository):
    model = HrEmployeeORM
    mapper = HrEmployeeMapper

    async def get_orm(self, employee_id: int) -> HrEmployeeORM | None:
        stmt = (
            select(HrEmployeeORM)
            .where(HrEmployeeORM.id == employee_id)
            .execution_options(populate_existing=True)
        )
        return await self.session.scalar(stmt)

    async def get_by_user(self, user_id: int) -> HrEmployeeORM | None:
        return await self.session.scalar(
            select(HrEmployeeORM).where(HrEmployeeORM.user_id == user_id)
        )

    async def get_by_pinfl(self, pinfl: str) -> HrEmployeeORM | None:
        return await self.session.scalar(select(HrEmployeeORM).where(HrEmployeeORM.pinfl == pinfl))

    def list_stmt(
        self,
        kind: EmployeeKind | None = None,
        status: EmployeeStatus | None = None,
        department_id: int | None = None,
        q: str | None = None,
    ) -> Select:
        stmt = select(HrEmployeeORM).order_by(HrEmployeeORM.full_name, HrEmployeeORM.id)
        if kind is not None:
            stmt = stmt.where(HrEmployeeORM.kind == kind)
        if status is not None:
            stmt = stmt.where(HrEmployeeORM.status == status)
        if department_id is not None:
            stmt = stmt.where(HrEmployeeORM.department_id == department_id)
        if q:
            like = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(
                    HrEmployeeORM.full_name.ilike(like),
                    HrEmployeeORM.pinfl.ilike(like),
                    HrEmployeeORM.phone.ilike(like),
                    HrEmployeeORM.email.ilike(like),
                )
            )
        return stmt


class HrEmployeeFileRepository(BaseRepository):
    model = HrEmployeeFileORM
    mapper = HrEmployeeFileMapper

    async def get_orm(self, employee_id: int, file_id: int) -> HrEmployeeFileORM | None:
        return await self.session.scalar(
            select(HrEmployeeFileORM).where(
                HrEmployeeFileORM.id == file_id, HrEmployeeFileORM.employee_id == employee_id
            )
        )


class HrAuditLogRepository(BaseRepository):
    model = HrAuditLogORM
    mapper = HrAuditLogMapper

    def list_stmt(self, entity: str | None = None, entity_id: int | None = None) -> Select:
        stmt = select(HrAuditLogORM).order_by(HrAuditLogORM.id.desc())
        if entity is not None:
            stmt = stmt.where(HrAuditLogORM.entity == entity)
        if entity_id is not None:
            stmt = stmt.where(HrAuditLogORM.entity_id == entity_id)
        return stmt
