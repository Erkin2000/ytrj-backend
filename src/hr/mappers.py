from src.application.mappers import actor
from src.hr.models.hr_model import (
    HrAuditLogORM,
    HrDepartmentORM,
    HrEmployeeFileORM,
    HrEmployeeORM,
    HrPositionORM,
)
from src.hr.schemas.hr_schema import (
    AuditLogDTO,
    ContractShortDTO,
    DepartmentDTO,
    EmployeeDTO,
    EmployeeFileDTO,
    EmployeeListItemDTO,
    PositionDTO,
    RefDTO,
)
from src.utils.base_rep.mappers.base import DataMapper


def ref(model: HrDepartmentORM | HrPositionORM | None) -> RefDTO | None:
    return RefDTO(id=model.id, name=model.name) if model else None


class HrDepartmentMapper(DataMapper):
    db_model = HrDepartmentORM
    schema = DepartmentDTO

    @classmethod
    def map_to_domain_entity(cls, data: HrDepartmentORM, employee_count: int = 0) -> DepartmentDTO:
        return DepartmentDTO(
            id=data.id,
            name=data.name,
            parent_id=data.parent_id,
            head_employee_id=data.head_employee_id,
            sort_order=data.sort_order,
            employee_count=employee_count,
        )


class HrPositionMapper(DataMapper):
    db_model = HrPositionORM
    schema = PositionDTO

    @classmethod
    def map_to_domain_entity(cls, data: HrPositionORM) -> PositionDTO:
        return PositionDTO(id=data.id, name=data.name, department=ref(data.department))


def _list_fields(data: HrEmployeeORM) -> dict:
    return {
        "id": data.id,
        "kind": data.kind,
        "status": data.status,
        "full_name": data.full_name,
        "department": ref(data.department),
        "position": ref(data.position),
        "phone": data.phone,
        "email": data.email,
        "hire_date": data.hire_date,
        "has_photo": bool(data.photo_path),
        "user_id": data.user_id,
    }


class HrEmployeeMapper(DataMapper):
    db_model = HrEmployeeORM
    schema = EmployeeDTO

    @classmethod
    def map_to_domain_entity(cls, data: HrEmployeeORM) -> EmployeeDTO:
        contract = data.contract
        return EmployeeDTO(
            **_list_fields(data),
            pinfl=data.pinfl,
            inn=data.inn,
            birth_date=data.birth_date,
            gender=data.gender,
            address=data.address,
            dismissal_date=data.dismissal_date,
            salary=data.salary,
            rate=data.rate,
            contract=ContractShortDTO(
                id=contract.id,
                number=contract.number,
                start_date=contract.start_date,
                end_date=contract.end_date,
                status=str(contract.status),
                contractor_id=contract.contractor_id,
            )
            if contract
            else None,
            verifix_employee_id=data.verifix_employee_id,
            education=data.education or [],
            experience=data.experience or [],
            languages=data.languages or [],
            duties=data.duties or [],
            notes=data.notes,
            created_by=actor(data.created_by),
            updated_by=actor(data.updated_by),
            created_at=data.created_at,
            updated_at=data.updated_at,
        )

    @staticmethod
    def map_to_list_item(data: HrEmployeeORM) -> EmployeeListItemDTO:
        return EmployeeListItemDTO(**_list_fields(data))


class HrEmployeeFileMapper(DataMapper):
    db_model = HrEmployeeFileORM
    schema = EmployeeFileDTO

    @classmethod
    def map_to_domain_entity(cls, data: HrEmployeeFileORM) -> EmployeeFileDTO:
        return EmployeeFileDTO(
            id=data.id,
            category=data.category,
            title=data.title,
            file_name=data.file_name,
            content_type=data.content_type,
            file_size=data.file_size,
            sha256=data.sha256,
            uploaded_by=actor(data.uploaded_by),
            created_at=data.created_at,
        )


class HrAuditLogMapper(DataMapper):
    db_model = HrAuditLogORM
    schema = AuditLogDTO

    @classmethod
    def map_to_domain_entity(cls, data: HrAuditLogORM) -> AuditLogDTO:
        return AuditLogDTO(
            id=data.id,
            user=actor(data.user),
            action=data.action,
            entity=data.entity,
            entity_id=data.entity_id,
            details=data.details,
            ip=data.ip,
            created_at=data.created_at,
        )
