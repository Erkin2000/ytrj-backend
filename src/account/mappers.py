from src.account.models.user_model import UserORM
from src.account.profile import missing_profile_fields
from src.account.schemas.user_schema import (
    BankShortDTO,
    CurrentUserDTO,
    Direction,
    UserDetailDTO,
    UserDTO,
    UserProfileDTO,
)
from src.rbac.access import effective_permissions
from src.rbac.mappers import RoleDataMapper
from src.rbac.permissions import RoleCode
from src.utils.base_rep.mappers.base import DataMapper


def _bank_short(model: UserORM) -> BankShortDTO | None:
    if model.bank is None:
        return None
    return BankShortDTO(id=model.bank.id, code=model.bank.code, name=model.bank.name)


def _base_fields(model: UserORM) -> dict:
    return {
        "id": model.id,
        "username": model.username,
        "full_name": model.full_name,
        "phone": model.phone,
        "email": model.email,
        "status": model.status,
        "role": RoleDataMapper.map_to_short(model.role),
        "bank": _bank_short(model),
        "organization": model.organization,
        "region": model.region,
        "has_password": model.hashed_password is not None,
        "sso_linked": model.sso_sub is not None,
        "is_direction_admin": model.is_direction_admin,
        "council_login_method": (
            model.council_login_method
            if model.role is not None and model.role.code == RoleCode.COUNCIL_MEMBER
            else None
        ),
        "last_login_at": model.last_login_at,
        "created_at": model.created_at,
    }


DIRECTIONS = {
    RoleCode.FUND_OPERATOR: Direction.FUND,
    RoleCode.BANK_EMPLOYEE: Direction.BANK,
    RoleCode.COUNCIL_MEMBER: Direction.COUNCIL,
}


def is_staff(role) -> bool:
    """Сотрудник — любой с ролью, кроме заявителя."""
    return role is not None and (role.is_superuser or role.code != RoleCode.APPLICANT)


class UserDataMapper(DataMapper):
    db_model = UserORM
    schema = UserDTO

    @staticmethod
    def map_to_domain_entity(model: UserORM) -> UserDTO:
        return UserDTO(**_base_fields(model))

    @staticmethod
    def map_to_detail(model: UserORM) -> UserDetailDTO:
        return UserDetailDTO(
            **_base_fields(model),
            passport_number=model.passport_number,
            pinfl=model.pinfl,
            inn=model.inn,
            gender=model.gender,
            date_of_birth=model.date_of_birth,
            updated_at=model.updated_at,
            permissions=sorted(effective_permissions(model)),
        )

    @staticmethod
    def map_to_current_user(model: UserORM) -> CurrentUserDTO:
        role = model.role
        return CurrentUserDTO(
            id=model.id,
            username=model.username,
            full_name=model.full_name,
            status=model.status,
            is_superuser=bool(role and role.is_superuser),
            permissions=effective_permissions(model),
            role=RoleDataMapper.map_to_short(role),
            bank_id=model.bank_id,
            is_direction_admin=model.is_direction_admin,
        )

    @staticmethod
    def map_to_profile(model: UserORM, permissions: list[str]) -> UserProfileDTO:
        role = model.role
        missing = missing_profile_fields(model)
        return UserProfileDTO(
            id=model.id,
            username=model.username,
            full_name=model.full_name,
            phone=model.phone,
            passport_number=model.passport_number,
            pinfl=model.pinfl,
            inn=model.inn,
            email=model.email,
            gender=model.gender,
            date_of_birth=model.date_of_birth,
            status=model.status,
            role=RoleDataMapper.map_to_short(role),
            bank=_bank_short(model),
            is_superuser=bool(role and role.is_superuser),
            is_staff=is_staff(role),
            is_direction_admin=model.is_direction_admin,
            direction=DIRECTIONS.get(role.code) if role else None,
            permissions=permissions,
            profile_complete=not missing,
            missing_fields=missing,
            last_login_at=model.last_login_at,
        )
