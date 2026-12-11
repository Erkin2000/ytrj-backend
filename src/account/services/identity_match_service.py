"""Поиск одного человека под несколькими учётками и нестыковок учётка ↔ кадры ↔ договор.

Пример: ПИНФЛ в договоре набран с ошибкой — регистрация по договору не нашла учётку,
под которой исполнитель уже входит, и создала вторую; договор оказался на ней.
"""

from collections.abc import Iterable

from sqlalchemy import or_, select

from src.account.identity import (
    MatchReason,
    fold_name,
    is_strong,
    match_reasons,
    name_key,
    phone_key,
)
from src.account.models.user_model import UserORM
from src.account.schemas.identity_schema import (
    CardIssueDTO,
    DuplicatePairDTO,
    DuplicatesReportDTO,
    IdentityUserDTO,
    InvalidPinflDTO,
    LinkedContractDTO,
    LinkedEmployeeDTO,
    SimilarUserDTO,
    UserLinksDTO,
)
from src.act.enums import ContractStatus
from src.act.models.act_model import ContractORM
from src.common.responses.exceptions import UserNotFoundException
from src.common.validators import is_valid_pinfl
from src.hr.models.hr_model import HrEmployeeORM
from src.rbac.access import effective_permissions
from src.rbac.mappers import RoleDataMapper
from src.rbac.models.role_model import RoleORM
from src.rbac.permissions import RoleCode
from src.utils.base_service import BaseService

SIMILAR_LIMIT = 10


def employee_dto(employee: HrEmployeeORM | None) -> LinkedEmployeeDTO | None:
    if employee is None:
        return None
    return LinkedEmployeeDTO(
        id=employee.id,
        full_name=employee.full_name,
        kind=employee.kind,
        status=employee.status,
        pinfl=employee.pinfl,
    )


def contract_dto(contract: ContractORM | None) -> LinkedContractDTO | None:
    if contract is None:
        return None
    return LinkedContractDTO(
        id=contract.id,
        number=contract.number,
        status=contract.status,
        start_date=contract.start_date,
        end_date=contract.end_date,
        contractor_id=contract.contractor_id,
        contractor_name=contract.contractor_name,
    )


class IdentityMatchService(BaseService):
    # ---------- загрузка ----------

    async def _employees_by_user(self, user_ids: Iterable[int]) -> dict[int, HrEmployeeORM]:
        ids = list(set(user_ids))
        if not ids:
            return {}
        rows = await self.db.session.scalars(
            select(HrEmployeeORM).where(HrEmployeeORM.user_id.in_(ids))
        )
        return {e.user_id: e for e in rows if e.user_id is not None}

    async def _contracts_by_user(self, user_ids: Iterable[int]) -> dict[int, list[ContractORM]]:
        ids = list(set(user_ids))
        if not ids:
            return {}
        rows = await self.db.session.scalars(
            select(ContractORM)
            .where(ContractORM.contractor_id.in_(ids))
            .order_by(ContractORM.id.desc())
        )
        out: dict[int, list[ContractORM]] = {}
        for contract in rows:
            out.setdefault(contract.contractor_id, []).append(contract)
        return out

    async def _identity_dtos(self, users: list[UserORM]) -> dict[int, IdentityUserDTO]:
        ids = [u.id for u in users]
        employees = await self._employees_by_user(ids)
        contracts = await self._contracts_by_user(ids)
        return {
            u.id: IdentityUserDTO(
                id=u.id,
                username=u.username,
                full_name=u.full_name,
                pinfl=u.pinfl,
                pinfl_valid=is_valid_pinfl(u.pinfl),
                phone=u.phone,
                status=u.status,
                role=RoleDataMapper.map_to_short(u.role),
                has_password=u.hashed_password is not None,
                sso_linked=u.sso_sub is not None,
                last_login_at=u.last_login_at,
                created_at=u.created_at,
                employee=employee_dto(employees.get(u.id)),
                contracts=[contract_dto(c) for c in contracts.get(u.id, [])],
            )
            for u in users
        }

    async def identity(self, user: UserORM) -> IdentityUserDTO:
        return (await self._identity_dtos([user]))[user.id]

    async def _staff_users(self) -> list[UserORM]:
        """Все, кроме заявителей: их немного, сравниваются целиком."""
        rows = await self.db.session.scalars(
            select(UserORM)
            .outerjoin(RoleORM, RoleORM.id == UserORM.role_id)
            .where(or_(RoleORM.id.is_(None), RoleORM.code != RoleCode.APPLICANT))
            .order_by(UserORM.id)
        )
        return list(rows.all())

    async def _applicant_candidates(
        self, pinfls: Iterable[str], names: Iterable[str | None], phones: Iterable[str | None]
    ) -> list[UserORM]:
        """Заявителей тысячи: берём только тех, у кого та же дата рождения в ПИНФЛ,
        та же фамилия или тот же телефон, — дальше сравнение в Python."""
        conditions = []
        prefixes = {p[:7] for p in pinfls if p}
        conditions += [UserORM.pinfl.startswith(prefix) for prefix in prefixes]
        surnames = {tokens[0] for tokens in map(fold_name, names) if len(tokens) >= 2}
        conditions += [UserORM.full_name.ilike(f"%{s}%") for s in surnames if len(s) >= 3]
        tails = {key for key in map(phone_key, phones) if key}
        conditions += [UserORM.phone.like(f"%{tail}") for tail in tails]
        if not conditions:
            return []
        rows = await self.db.session.scalars(
            select(UserORM)
            .join(RoleORM, RoleORM.id == UserORM.role_id)
            .where(RoleORM.code == RoleCode.APPLICANT, or_(*conditions))
            .limit(500)
        )
        return list(rows.all())

    # ---------- похожие на одного человека ----------

    async def find_similar(
        self,
        *,
        pinfl: str | None,
        full_name: str | None,
        phone: str | None,
        exclude_user_ids: Iterable[int] = (),
    ) -> list[SimilarUserDTO]:
        """Учётки, похожие на человека с этими данными (до регистрации или привязки)."""
        excluded = set(exclude_user_ids)
        pool = await self._staff_users()
        pool += await self._applicant_candidates([pinfl or ""], [full_name], [phone])
        found: dict[int, tuple[UserORM, list[MatchReason]]] = {}
        for user in pool:
            if user.id in excluded or user.id in found:
                continue
            reasons = match_reasons(pinfl, full_name, phone, user.pinfl, user.full_name, user.phone)
            if reasons:
                found[user.id] = (user, reasons)
        if not found:
            return []
        ranked = sorted(
            found.values(),
            key=lambda item: (not is_strong(item[1]), -len(item[1]), item[0].id),
        )[:SIMILAR_LIMIT]
        dtos = await self._identity_dtos([user for user, _ in ranked])
        return [
            SimilarUserDTO(**dtos[user.id].model_dump(), reasons=reasons, strong=is_strong(reasons))
            for user, reasons in ranked
        ]

    async def similar_to_user(self, user_id: int) -> list[SimilarUserDTO]:
        user = await self.db.user.get_orm_by_id(user_id)
        if user is None:
            raise UserNotFoundException()
        return await self.find_similar(
            pinfl=user.pinfl,
            full_name=user.full_name,
            phone=user.phone,
            exclude_user_ids=[user.id],
        )

    async def links(self, user_id: int) -> UserLinksDTO:
        user = await self.db.user.get_orm_by_id(user_id)
        if user is None:
            raise UserNotFoundException()
        employee = (await self._employees_by_user([user_id])).get(user_id)
        contracts = (await self._contracts_by_user([user_id])).get(user_id, [])
        approver = await self.db.session.scalars(
            select(ContractORM)
            .where(ContractORM.approver_id == user_id)
            .order_by(ContractORM.id.desc())
        )
        return UserLinksDTO(
            employee=employee_dto(employee),
            contracts=[contract_dto(c) for c in contracts],
            approver_contracts=[contract_dto(c) for c in approver],
        )

    # ---------- отчёт для Super Admin ----------

    async def duplicates_report(self) -> DuplicatesReportDTO:
        staff = await self._staff_users()
        employees = list(await self.db.session.scalars(select(HrEmployeeORM)))
        applicants = await self._applicant_candidates(
            [u.pinfl for u in staff if u.pinfl] + [e.pinfl for e in employees if e.pinfl],
            [u.full_name for u in staff],
            [u.phone for u in staff],
        )
        users = {u.id: u for u in staff + applicants}
        dtos = await self._identity_dtos(list(users.values()))

        # Пары: хотя бы одна учётка — не заявитель (двое заявителей — не наша забота).
        staff_ids = {u.id for u in staff}
        by_key: dict[object, set[int]] = {}
        for user in users.values():
            keys: list[object] = []
            if user.pinfl:
                keys.append(("p", user.pinfl[:7]))
            if (key := name_key(user.full_name)) is not None:
                keys.append(("n", key))
            if (key := phone_key(user.phone)) is not None:
                keys.append(("t", key))
            for key in keys:
                by_key.setdefault(key, set()).add(user.id)
        candidate_pairs: set[tuple[int, int]] = set()
        for ids in by_key.values():
            ordered = sorted(ids)
            for i, a in enumerate(ordered):
                for b in ordered[i + 1 :]:
                    if a in staff_ids or b in staff_ids:
                        candidate_pairs.add((a, b))
        # Близкий ПИНФЛ считается только вместе с именем, поэтому корзин по дате рождения,
        # имени и телефону достаточно: полный перебор пар не нужен.

        pairs: list[DuplicatePairDTO] = []
        for a_id, b_id in candidate_pairs:
            a, b = users[a_id], users[b_id]
            reasons = match_reasons(a.pinfl, a.full_name, a.phone, b.pinfl, b.full_name, b.phone)
            if reasons:
                pairs.append(
                    DuplicatePairDTO(
                        users=[dtos[a_id], dtos[b_id]], reasons=reasons, strong=is_strong(reasons)
                    )
                )
        pairs.sort(key=lambda p: (not p.strong, -len(p.reasons), p.users[0].id))

        # ПИНФЛ с неверной контрольной цифрой.
        invalid: list[InvalidPinflDTO] = []
        for user in staff:
            if user.pinfl and not is_valid_pinfl(user.pinfl):
                invalid.append(InvalidPinflDTO(pinfl=user.pinfl, user=dtos[user.id]))
        for employee in employees:
            if employee.pinfl and not is_valid_pinfl(employee.pinfl):
                invalid.append(
                    InvalidPinflDTO(
                        pinfl=employee.pinfl,
                        employee=employee_dto(employee),
                        user=dtos.get(employee.user_id) if employee.user_id else None,
                    )
                )

        # Карточки в кадрах против учётки и договора.
        contract_ids = {e.contract_id for e in employees if e.contract_id}
        contracts = (
            {
                c.id: c
                for c in await self.db.session.scalars(
                    select(ContractORM).where(ContractORM.id.in_(contract_ids))
                )
            }
            if contract_ids
            else {}
        )
        missing = {
            c.contractor_id
            for c in contracts.values()
            if c.contractor_id and c.contractor_id not in dtos
        } | {e.user_id for e in employees if e.user_id and e.user_id not in dtos}
        if missing:
            extra = list(
                await self.db.session.scalars(select(UserORM).where(UserORM.id.in_(missing)))
            )
            users.update({u.id: u for u in extra})
            dtos.update(await self._identity_dtos(extra))

        card_contract: list[CardIssueDTO] = []
        card_pinfl: list[CardIssueDTO] = []
        for employee in employees:
            user_dto = dtos.get(employee.user_id) if employee.user_id else None
            contract = contracts.get(employee.contract_id) if employee.contract_id else None
            if contract is not None and contract.contractor_id != employee.user_id:
                card_contract.append(
                    CardIssueDTO(
                        employee=employee_dto(employee),
                        user=user_dto,
                        contract=contract_dto(contract),
                        contractor=dtos.get(contract.contractor_id)
                        if contract.contractor_id
                        else None,
                    )
                )
            user = users.get(employee.user_id) if employee.user_id else None
            if user is not None and user.pinfl and employee.pinfl and user.pinfl != employee.pinfl:
                card_pinfl.append(CardIssueDTO(employee=employee_dto(employee), user=user_dto))

        # Исполнитель с действующим договором, но без доступа к своим далолатнома.
        no_access: list[IdentityUserDTO] = []
        for user in staff:
            if user.role is None or user.role.code != RoleCode.CONTRACTOR:
                continue
            active = [c for c in dtos[user.id].contracts if c.status == ContractStatus.ACTIVE]
            if active and "acts.read" not in effective_permissions(user):
                no_access.append(dtos[user.id])

        return DuplicatesReportDTO(
            pairs=pairs,
            invalid_pinfls=invalid,
            card_contract_mismatch=card_contract,
            card_pinfl_mismatch=card_pinfl,
            contractors_without_access=no_access,
        )
