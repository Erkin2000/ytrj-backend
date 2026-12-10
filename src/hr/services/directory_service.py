"""Справочники кадров: отделы (дерево) и должности."""

from src.common.responses.exceptions import (
    HrDepartmentCycleException,
    HrDepartmentInUseException,
    HrDepartmentNotFoundException,
    HrEmployeeNotFoundException,
    HrPositionInUseException,
    HrPositionNotFoundException,
)
from src.hr.mappers import HrDepartmentMapper, HrPositionMapper
from src.hr.models.hr_model import HrDepartmentORM, HrEmployeeORM, HrPositionORM
from src.hr.schemas.hr_schema import (
    DepartmentCreateDTO,
    DepartmentDTO,
    DepartmentUpdateDTO,
    PositionCreateDTO,
    PositionDTO,
    PositionUpdateDTO,
)
from src.utils.base_service import BaseService


class HrDirectoryService(BaseService):
    # ---------- отделы ----------

    async def list_departments(self) -> list[DepartmentDTO]:
        rows = await self.db.hr_department.get_list_with_counts()
        return [HrDepartmentMapper.map_to_domain_entity(d, n) for d, n in rows]

    async def create_department(self, data: DepartmentCreateDTO) -> DepartmentDTO:
        if data.parent_id is not None:
            await self._department(data.parent_id)
        await self._check_head(data.head_employee_id)
        department = HrDepartmentORM(**data.model_dump())
        self.db.session.add(department)
        await self.db.commit()
        return HrDepartmentMapper.map_to_domain_entity(department)

    async def update_department(
        self, department_id: int, data: DepartmentUpdateDTO
    ) -> DepartmentDTO:
        department = await self._department(department_id)
        values = data.model_dump(exclude_unset=True)
        if "name" in values and values["name"] is None:
            values.pop("name")
        if values.get("parent_id") is not None:
            await self._department(values["parent_id"])
            await self._check_cycle(department_id, values["parent_id"])
        if "head_employee_id" in values:
            await self._check_head(values["head_employee_id"])
        for key, value in values.items():
            setattr(department, key, value)
        await self.db.commit()
        return HrDepartmentMapper.map_to_domain_entity(department)

    async def delete_department(self, department_id: int) -> None:
        department = await self._department(department_id)
        if await self.db.hr_department.in_use(department_id):
            raise HrDepartmentInUseException()
        await self.db.session.delete(department)
        await self.db.commit()

    async def _department(self, department_id: int) -> HrDepartmentORM:
        department = await self.db.hr_department.get_orm(department_id)
        if department is None:
            raise HrDepartmentNotFoundException()
        return department

    async def _check_cycle(self, department_id: int, parent_id: int) -> None:
        parents = await self.db.hr_department.parent_map()
        current: int | None = parent_id
        seen: set[int] = set()
        while current is not None and current not in seen:
            if current == department_id:
                raise HrDepartmentCycleException()
            seen.add(current)
            current = parents.get(current)

    async def _check_head(self, employee_id: int | None) -> None:
        if (
            employee_id is not None
            and await self.db.session.get(HrEmployeeORM, employee_id) is None
        ):
            raise HrEmployeeNotFoundException(field="head_employee_id")

    # ---------- должности ----------

    async def list_positions(self, department_id: int | None = None) -> list[PositionDTO]:
        return [
            HrPositionMapper.map_to_domain_entity(p)
            for p in await self.db.hr_position.get_list(department_id)
        ]

    async def create_position(self, data: PositionCreateDTO) -> PositionDTO:
        if data.department_id is not None:
            await self._department(data.department_id)
        position = HrPositionORM(**data.model_dump())
        self.db.session.add(position)
        await self.db.commit()
        await self.db.session.refresh(position, ["department"])
        return HrPositionMapper.map_to_domain_entity(position)

    async def update_position(self, position_id: int, data: PositionUpdateDTO) -> PositionDTO:
        position = await self._position(position_id)
        values = data.model_dump(exclude_unset=True)
        if "name" in values and values["name"] is None:
            values.pop("name")
        if values.get("department_id") is not None:
            await self._department(values["department_id"])
        for key, value in values.items():
            setattr(position, key, value)
        await self.db.commit()
        await self.db.session.refresh(position, ["department"])
        return HrPositionMapper.map_to_domain_entity(position)

    async def delete_position(self, position_id: int) -> None:
        position = await self._position(position_id)
        if await self.db.hr_position.in_use(position_id):
            raise HrPositionInUseException()
        await self.db.session.delete(position)
        await self.db.commit()

    async def _position(self, position_id: int) -> HrPositionORM:
        position = await self.db.hr_position.get_orm(position_id)
        if position is None:
            raise HrPositionNotFoundException()
        return position
