"""Настройки подписи актов: читать может любой сотрудник (холст подписи строится по ним),
менять — только Super Admin."""

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from src.account.models.user_model import UserORM
from src.account.schemas.user_schema import CurrentUserDTO
from src.act.models.act_model import ActSigningSettingsORM
from src.act.schemas.signing_schema import ActSigningSettingsDTO, ActSigningSettingsViewDTO
from src.application.mappers import actor
from src.common.responses.exceptions import PermissionDeniedException
from src.utils.base_service import BaseService

logger = logging.getLogger(__name__)
SETTINGS_ID = 1


def parse(data: dict | None) -> ActSigningSettingsDTO:
    """Сохранённое — поверх значений по умолчанию; битая запись не мешает подписывать."""
    try:
        return ActSigningSettingsDTO.model_validate(data or {})
    except ValueError:
        logger.exception("Invalid act_signing_settings row, falling back to defaults")
        return ActSigningSettingsDTO()


async def load_signing_settings(session: AsyncSession) -> ActSigningSettingsDTO:
    row = await session.get(ActSigningSettingsORM, SETTINGS_ID, populate_existing=True)
    return parse(row.data if row else None)


class ActSigningSettingsService(BaseService):
    async def get(self) -> ActSigningSettingsViewDTO:
        session = self.db.session
        row = await session.get(ActSigningSettingsORM, SETTINGS_ID, populate_existing=True)
        settings = parse(row.data if row else None)
        editor = (
            await session.get(UserORM, row.updated_by_id) if row and row.updated_by_id else None
        )
        return ActSigningSettingsViewDTO(
            **settings.model_dump(),
            updated_at=row.updated_at if row else None,
            updated_by=actor(editor),
        )

    async def update(
        self, user: CurrentUserDTO, data: ActSigningSettingsDTO
    ) -> ActSigningSettingsViewDTO:
        if not user.is_superuser:
            raise PermissionDeniedException()
        row = await self.db.session.get(ActSigningSettingsORM, SETTINGS_ID)
        if row is None:
            row = ActSigningSettingsORM(id=SETTINGS_ID)
            self.db.session.add(row)
        row.data = data.model_dump(mode="json")
        row.updated_by_id = user.id
        await self.db.commit()
        return await self.get()

    async def reset(self, user: CurrentUserDTO) -> ActSigningSettingsViewDTO:
        return await self.update(user, ActSigningSettingsDTO())
