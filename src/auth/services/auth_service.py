import asyncio
import logging
from datetime import UTC, datetime

from src.account.mappers import UserDataMapper
from src.account.models.user_model import CouncilLoginMethod, UserORM, UserStatus
from src.account.schemas.user_schema import (
    CurrentUserDTO,
    ImpersonationInfoDTO,
    UserAddDTO,
    UserProfileDTO,
    UserProfileUpdateDTO,
)
from src.auth.schemas.auth_schema import (
    ChangePasswordDTO,
    EimzoCertificateDTO,
    LoginDTO,
    LoginTokensDTO,
    RefreshTokenCreateDTO,
    SSOAuthorizeDTO,
    SSOCallbackDTO,
    SSOMockLoginDTO,
    SSOProfileDTO,
    SSOSite,
    TokenPairDTO,
)
from src.auth.services.eimzo_service import EimzoService
from src.auth.services.impersonation_service import ImpersonationService
from src.auth.services.password_service import hash_password, verify_password
from src.auth.services.sso_service import YiaSSOService
from src.auth.services.token_service import TokenService
from src.common.responses.exceptions import (
    ApplicantLoginViaSSOException,
    CouncilLoginViaEimzoException,
    CouncilLoginViaPasswordException,
    EimzoLoginNotAllowedException,
    ExpiredRefreshTokenException,
    ImpersonationEndedException,
    InvalidCredentialsException,
    InvalidCurrentPasswordException,
    PasswordLoginNotAllowedException,
    RefreshTokenNotFoundException,
    RefreshTokenRevokedException,
    SamePasswordException,
    SSOException,
    UserBlockedException,
    UserNotFoundException,
)
from src.config import settings
from src.rbac.permissions import RoleCode
from src.utils.base_service import BaseService

logger = logging.getLogger(__name__)


class AuthService(BaseService):
    token_service = TokenService()
    sso_service = YiaSSOService()
    eimzo_service = EimzoService()

    # ---------- токены ----------

    async def _issue_tokens(
        self,
        user_id: int,
        user_agent: str | None = None,
        ip_address: str | None = None,
        *,
        touch_login: bool = False,
    ) -> TokenPairDTO:
        access_token = self.token_service.create_access_token(user_id)
        refresh_token = self.token_service.create_refresh_token(user_id)

        await self.db.refresh_token.add(
            RefreshTokenCreateDTO(
                user_id=user_id,
                refresh_token=refresh_token,
                expires_at=datetime.now(UTC) + self.token_service.refresh_expire,
                user_agent=user_agent[:512] if user_agent else None,
                ip_address=ip_address,
            )
        )

        if touch_login:
            await self.db.user.touch_last_login(user_id)

        await self.db.commit()

        return TokenPairDTO(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=int(self.token_service.access_expire.total_seconds()),
        )

    async def login(
        self,
        data: LoginDTO,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> LoginTokensDTO:
        user = await self.db.user.get_orm_by_username(data.username)

        is_valid = await asyncio.to_thread(
            verify_password,
            data.password,
            user.hashed_password if user else None,
        )

        if user is None or not is_valid:
            raise InvalidCredentialsException()

        # Заявители входят только через YIA SSO; пароль — для внутренних ролей.
        if self._is_applicant(user):
            raise ApplicantLoginViaSSOException()
        # Член Совета — только если Super Admin выбрал ему вход по паролю.
        if self._is_council_member(user) and not self._council_uses_password(user):
            raise CouncilLoginViaEimzoException()

        if user.status != UserStatus.ACTIVE:
            raise UserBlockedException()

        return await self._complete_login(user, user_agent, ip_address)

    async def _complete_login(
        self,
        user: UserORM,
        user_agent: str | None,
        ip_address: str | None,
    ) -> LoginTokensDTO:
        """Общий финал входа: access/refresh-токены и срок жизни access."""
        tokens = await self._issue_tokens(user.id, user_agent, ip_address, touch_login=True)
        return LoginTokensDTO(
            access_token=tokens.access_token,
            refresh_token=tokens.refresh_token,
            expires_in=tokens.expires_in,
        )

    @staticmethod
    def _is_applicant(user: UserORM) -> bool:
        return user.role is not None and user.role.code == RoleCode.APPLICANT

    @staticmethod
    def _is_council_member(user: UserORM) -> bool:
        return user.role is not None and user.role.code == RoleCode.COUNCIL_MEMBER

    @staticmethod
    def _council_uses_password(user: UserORM) -> bool:
        return user.council_login_method == CouncilLoginMethod.PASSWORD

    async def refresh_tokens(
        self,
        refresh_token: str,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> TokenPairDTO:
        payload = self.token_service.decode_refresh_token(refresh_token)
        user_id = int(payload["sub"])

        token_db = await self.db.refresh_token.get_one_or_none(refresh_token=refresh_token)

        if token_db is None or token_db.user_id != user_id:
            raise RefreshTokenNotFoundException()
        if token_db.is_revoked:
            raise RefreshTokenRevokedException()
        if token_db.expires_at < datetime.now(UTC):
            raise ExpiredRefreshTokenException()

        user = await self.db.user.get_orm_by_id(user_id)
        if user is None:
            raise UserNotFoundException()
        if user.status != UserStatus.ACTIVE:
            raise UserBlockedException()

        impersonation_id = token_db.impersonation_id or payload.get("imp")
        await self.db.refresh_token.delete(id=token_db.id)
        if impersonation_id is not None:
            # Вход Super Admin под пользователем: новая пара — только пока сессия жива.
            service = ImpersonationService(self.db)
            session = await service.active_session(int(impersonation_id), user_id)
            if session is None:
                await self.db.commit()
                raise ImpersonationEndedException()
            tokens = await service.issue_tokens(session, user_agent, ip_address)
            return TokenPairDTO(
                access_token=tokens.access_token,
                refresh_token=tokens.refresh_token,
                expires_in=tokens.expires_in,
            )
        return await self._issue_tokens(user_id, user_agent, ip_address)

    async def logout(self, refresh_token: str) -> None:
        token = await self.db.refresh_token.get_one_or_none(refresh_token=refresh_token)
        if token is None:
            raise RefreshTokenNotFoundException()

        await self.db.refresh_token.delete(id=token.id)
        await self.db.commit()

    async def logout_everywhere(self, user_id: int) -> None:
        await self.db.refresh_token.delete(user_id=user_id)
        await self.db.commit()

    async def change_password(self, user_id: int, data: ChangePasswordDTO) -> TokenPairDTO:
        user = await self.db.user.get_orm_by_id(user_id)
        if user is None:
            raise UserNotFoundException()
        if self._is_applicant(user) or user.hashed_password is None:
            raise PasswordLoginNotAllowedException()

        is_valid = await asyncio.to_thread(
            verify_password,
            data.current_password,
            user.hashed_password,
        )
        if not is_valid:
            raise InvalidCurrentPasswordException()
        if data.current_password == data.new_password:
            raise SamePasswordException()

        user.hashed_password = await asyncio.to_thread(hash_password, data.new_password)

        # Прежние сессии закрываем и сразу выдаём новую пару токенов.
        await self.db.refresh_token.delete(user_id=user_id)
        return await self._issue_tokens(user_id)

    # ---------- профиль ----------

    async def get_profile(self, current: CurrentUserDTO) -> UserProfileDTO:
        user = await self.db.user.get_orm_by_id(current.id)
        if user is None:
            raise UserNotFoundException()

        # Суперпользователь имеет все права без явного назначения —
        # фронтенду отдаём полный список кодов.
        if current.is_superuser:
            permissions = [p.code for p in await self.db.permission.get_all()]
        else:
            permissions = sorted(current.permissions)

        profile = UserDataMapper.map_to_profile(user, permissions)
        if current.impersonation_id is not None and current.impersonation_expires_at:
            profile.impersonation = ImpersonationInfoDTO(
                id=current.impersonation_id,
                admin_id=current.impersonator_id,
                admin_name=current.impersonator_name or "",
                expires_at=current.impersonation_expires_at,
            )
        return profile

    async def update_profile(
        self, current: CurrentUserDTO, data: UserProfileUpdateDTO
    ) -> UserProfileDTO:
        """Пользователь дополняет собственный профиль: телефон, паспорт, ИНН,
        email, пол, дата рождения. Ф.И.О. и ПИНФЛ приходят из YIA SSO и в DTO
        отсутствуют (extra=forbid), поэтому изменить их этим методом нельзя."""
        user = await self.db.user.get_orm_by_id(current.id)
        if user is None:
            raise UserNotFoundException()

        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(user, field, value)

        await self.db.commit()
        return await self.get_profile(current)

    # ---------- YIA SSO ----------

    def sso_authorize(self, site: SSOSite = SSOSite.MAIN) -> SSOAuthorizeDTO:
        return self.sso_service.build_authorize_url(site)

    async def sso_callback(
        self,
        data: SSOCallbackDTO,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> LoginTokensDTO:
        # Порядок как в sso_integration.md: сверяем state, смотрим error,
        # затем сразу меняем code (живёт 60 секунд) на профиль.
        site = self.sso_service.verify_state(data.state)
        self.sso_service.check_callback_error(data.error)
        if not data.code:
            raise SSOException("SSO code is missing")

        profile = await self.sso_service.exchange_code(data.code, site)
        return await self._login_with_sso_profile(profile, user_agent, ip_address)

    async def sso_mock_login(
        self,
        data: SSOMockLoginDTO,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> LoginTokensDTO:
        if not settings.SSO_MOCK:
            raise SSOException("Mock SSO login is disabled")

        profile = SSOProfileDTO(
            sub=data.sub or f"mock-{data.pinfl}",
            full_name=data.full_name,
            pinfl=data.pinfl,
        )
        return await self._login_with_sso_profile(profile, user_agent, ip_address)

    async def _login_with_sso_profile(
        self,
        profile: SSOProfileDTO,
        user_agent: str | None,
        ip_address: str | None,
    ) -> LoginTokensDTO:
        # Через YIA Portal входят все роли: заявитель создаётся автоматически,
        # сотрудник (Фонд, банк, Совет) заранее заведён Super Admin по ПИНФЛ.
        user = await self._find_or_create_sso_user(profile)

        # Член Совета входит ключом E-IMZO или по паролю, но не через портал.
        if self._is_council_member(user):
            uses_password = self._council_uses_password(user)
            await self.db.rollback()
            if uses_password:
                raise CouncilLoginViaPasswordException()
            raise CouncilLoginViaEimzoException()

        if user.status != UserStatus.ACTIVE:
            raise UserBlockedException()

        return await self._complete_login(user, user_agent, ip_address)

    # ---------- E-IMZO ----------

    async def eimzo_login(
        self,
        code: str,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> LoginTokensDTO:
        """Вход члена Совета ключом E-IMZO: code моста меняется на сертификат,
        пользователь ищется по ПИНФЛ сертификата. Учётную запись заранее заводит
        Super Admin с ролью «Член Совета» и ПИНФЛ; автоматически никто не создаётся."""
        certificate = await self.eimzo_service.verify_code(code)
        user = await self._find_eimzo_user(certificate)

        if user.status != UserStatus.ACTIVE:
            raise UserBlockedException()

        return await self._complete_login(user, user_agent, ip_address)

    async def _find_eimzo_user(self, certificate: EimzoCertificateDTO) -> UserORM:
        user = await self.db.user.get_orm_by_pinfl(certificate.pinfl)
        if user is None or not self._is_council_member(user):
            logger.info("E-IMZO sign-in refused: no council member with this PINFL")
            raise EimzoLoginNotAllowedException()
        if self._council_uses_password(user):
            raise CouncilLoginViaPasswordException()
        return user

    async def _find_or_create_sso_user(self, profile: SSOProfileDTO) -> UserORM:
        """Определяет существующий профиль по sub портала, затем по ПИНФЛ
        (пользователь, заведённый до перехода на YIA SSO), иначе создаёт
        заявителя. Сотрудники находятся по ПИНФЛ, который указал Super Admin.
        Ф.И.О. и ПИНФЛ всегда обновляются из источника."""
        user = await self.db.user.get_orm_by_sso_sub(profile.sub)

        if user is None and profile.pinfl:
            user = await self.db.user.get_orm_by_pinfl(profile.pinfl)

        if user is None:
            return await self._create_applicant(profile)

        if user.sso_sub and user.sso_sub != profile.sub:
            # Профиль с этим ПИНФЛ был привязан к другой учётке портала.
            logger.warning(
                "YIA SSO sub changed for user %s (pinfl match): %s -> %s",
                user.id,
                user.sso_sub,
                profile.sub,
            )
        user.sso_sub = profile.sub
        user.full_name = profile.full_name
        if profile.pinfl and profile.pinfl != user.pinfl:
            if user.pinfl is None:
                user.pinfl = profile.pinfl
            else:
                # ПИНФЛ в профиле уже есть и отличается от переданного порталом —
                # не перезаписываем молча, это повод для ручной проверки.
                logger.warning(
                    "YIA SSO pinfl mismatch for user %s: stored=%s, portal=%s",
                    user.id,
                    user.pinfl,
                    profile.pinfl,
                )

        await self.db.flush()
        return user

    async def _create_applicant(self, profile: SSOProfileDTO) -> UserORM:
        applicant_role = await self.db.role.get_by_code(RoleCode.APPLICANT)

        username = profile.pinfl or f"sso_{profile.sub}"
        if await self.db.user.get_orm_by_username(username):
            username = f"sso_{profile.sub}"

        await self.db.user.add(
            UserAddDTO(
                username=username,
                role_id=applicant_role.id if applicant_role else None,
                sso_sub=profile.sub,
                full_name=profile.full_name,
                pinfl=profile.pinfl,
                region=profile.region,
            )
        )
        await self.db.flush()
        user = await self.db.user.get_orm_by_sso_sub(profile.sub)
        if user is None:
            raise UserNotFoundException()
        return user
