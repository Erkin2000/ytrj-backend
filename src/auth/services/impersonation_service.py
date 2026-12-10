"""Вход Super Admin под другим пользователем.

Super Admin получает пару токенов целевого пользователя с claim `imp` (id сессии) и
работает в админ-панели его глазами и с его правами. Каждая сессия записывается в
журнал `impersonation_sessions` (кто, под кем, когда, откуда, зачем), живёт не дольше
`IMPERSONATION_MINUTES` и действует, только пока вошедший остаётся активным Super Admin.
Завершение сессии (`stop`) сразу делает недействительными её токены.
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, or_, select

from src.account.mappers import is_staff
from src.account.schemas.user_schema import CurrentUserDTO, UserStatus
from src.auth.models.impersonation_model import ImpersonationSessionORM
from src.auth.models.refresh_token_model import RefreshTokenORM
from src.auth.schemas.auth_schema import (
    ImpersonateDTO,
    ImpersonationDTO,
    LoginTokensDTO,
    RefreshTokenCreateDTO,
)
from src.auth.services.token_service import TokenService
from src.common.responses.exceptions import (
    ImpersonationEndedException,
    ImpersonationTargetException,
    NotImpersonatingException,
)
from src.config import settings
from src.utils.db_manager import DBManager


def _now() -> datetime:
    return datetime.now(UTC)


class ImpersonationService:
    def __init__(self, db: DBManager):
        self.db = db
        self.tokens = TokenService()

    async def active_session(
        self, session_id: int, target_id: int
    ) -> ImpersonationSessionORM | None:
        """Живая сессия для этого пользователя, если вошедший всё ещё активный Super Admin."""
        session = await self.db.session.scalar(
            select(ImpersonationSessionORM).where(
                ImpersonationSessionORM.id == session_id,
                ImpersonationSessionORM.target_id == target_id,
                ImpersonationSessionORM.ended_at.is_(None),
                ImpersonationSessionORM.expires_at > _now(),
            )
        )
        if session is None or session.admin_id is None:
            return None
        admin = await self.db.user.get_access(session.admin_id)
        if admin is None or not admin.is_active or not admin.is_superuser:
            return None
        return session

    async def issue_tokens(
        self,
        session: ImpersonationSessionORM,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> LoginTokensDTO:
        """Пара токенов сессии; refresh не переживает саму сессию."""
        target_id = session.target_id
        if target_id is None:
            raise ImpersonationEndedException()
        access_token = self.tokens.create_access_token(target_id, session.id)
        refresh_token = self.tokens.create_refresh_token(target_id, session.id)
        await self.db.refresh_token.add(
            RefreshTokenCreateDTO(
                user_id=target_id,
                refresh_token=refresh_token,
                expires_at=min(_now() + self.tokens.refresh_expire, session.expires_at),
                user_agent=user_agent[:512] if user_agent else None,
                ip_address=ip_address,
                impersonation_id=session.id,
            )
        )
        await self.db.commit()
        remaining = int((session.expires_at - _now()).total_seconds())
        return LoginTokensDTO(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=max(1, min(int(self.tokens.access_expire.total_seconds()), remaining)),
        )

    async def start(
        self,
        admin: CurrentUserDTO,
        data: ImpersonateDTO,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> LoginTokensDTO:
        target = await self.db.user.get_orm_by_id(data.user_id)
        if (
            target is None
            or target.id == admin.id
            or target.status != UserStatus.ACTIVE
            or (target.role is not None and target.role.is_superuser)
            or not is_staff(target.role)
        ):
            raise ImpersonationTargetException()

        session = ImpersonationSessionORM(
            admin_id=admin.id,
            target_id=target.id,
            admin_name=(admin.full_name or admin.username)[:255],
            target_name=(target.full_name or target.username)[:255],
            reason=(data.reason or "").strip() or None,
            user_agent=user_agent[:512] if user_agent else None,
            ip_address=ip_address,
            expires_at=_now() + timedelta(minutes=settings.IMPERSONATION_MINUTES),
        )
        self.db.session.add(session)
        await self.db.session.flush()
        return await self.issue_tokens(session, user_agent, ip_address)

    async def stop(self, current: CurrentUserDTO) -> None:
        if current.impersonation_id is None:
            raise NotImpersonatingException()
        session = await self.db.session.get(ImpersonationSessionORM, current.impersonation_id)
        if session is not None and session.ended_at is None:
            session.ended_at = _now()
        await self.db.session.execute(
            delete(RefreshTokenORM).where(
                RefreshTokenORM.impersonation_id == current.impersonation_id
            )
        )
        await self.db.commit()

    async def journal(self, user_id: int | None = None, limit: int = 100) -> list[ImpersonationDTO]:
        stmt = select(ImpersonationSessionORM).order_by(ImpersonationSessionORM.id.desc())
        if user_id is not None:
            stmt = stmt.where(
                or_(
                    ImpersonationSessionORM.admin_id == user_id,
                    ImpersonationSessionORM.target_id == user_id,
                )
            )
        now = _now()
        rows = await self.db.session.scalars(stmt.limit(limit))
        return [
            ImpersonationDTO(
                id=row.id,
                admin_id=row.admin_id,
                admin_name=row.admin_name,
                target_id=row.target_id,
                target_name=row.target_name,
                reason=row.reason,
                ip_address=row.ip_address,
                user_agent=row.user_agent,
                started_at=row.started_at,
                expires_at=row.expires_at,
                ended_at=row.ended_at,
                active=row.ended_at is None and row.expires_at > now,
            )
            for row in rows
        ]
