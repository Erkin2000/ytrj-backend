from datetime import UTC, datetime

from src.account.schemas.user_schema import CurrentUserDTO
from src.common.responses.exceptions import VacancyNotFoundException, VacancyScheduleException
from src.utils.base_service import BaseService
from src.vacancy.enums import ACTIVE_PERIOD, VacancyState, VacancyStatus
from src.vacancy.mappers import VacancyDataMapper, vacancy_state
from src.vacancy.models.vacancy_model import VacancyORM, VacancyTranslationORM
from src.vacancy.schemas.vacancy_schema import (
    VacancyCreateDTO,
    VacancyDTO,
    VacancyFilterDTO,
    VacancyPublicDTO,
    VacancyTranslationDTO,
    VacancyUpdateDTO,
)

FIELDS = (
    "department",
    "location",
    "employment_type",
    "salary",
    "contact_phone",
    "contact_email",
    "apply_url",
)


def utcnow() -> datetime:
    return datetime.now(UTC)


class VacancyService(BaseService):
    # ---------- сайт ----------

    async def get_public_page(
        self, is_archived: bool, page: int | None, per_page: int | None
    ) -> dict:
        return await self.db.vacancy.get_public_page(is_archived, utcnow(), page, per_page)

    async def get_public_detail(self, vacancy_id: int) -> VacancyPublicDTO:
        vacancy = await self.db.vacancy.get_public(vacancy_id, utcnow())
        if vacancy is None:
            raise VacancyNotFoundException()
        return VacancyDataMapper.map_to_public(vacancy)

    # ---------- управление ----------

    async def get_page(
        self, filters: VacancyFilterDTO, page: int | None, per_page: int | None
    ) -> dict:
        return await self.db.vacancy.get_page(filters, utcnow(), page, per_page)

    async def get_detail(self, vacancy_id: int) -> VacancyDTO:
        return VacancyDataMapper.map_to_domain_entity(await self._get(vacancy_id))

    async def create(self, user: CurrentUserDTO, data: VacancyCreateDTO) -> VacancyDTO:
        vacancy = VacancyORM(created_by_id=user.id, updated_by_id=user.id)
        self._schedule(vacancy, data.status, data.publish_at, utcnow())
        for name in FIELDS:
            setattr(vacancy, name, getattr(data, name))
        self._apply_translations(vacancy, data.translations)
        self.db.session.add(vacancy)
        await self.db.commit()
        return await self.get_detail(vacancy.id)

    async def update(
        self, user: CurrentUserDTO, vacancy_id: int, data: VacancyUpdateDTO
    ) -> VacancyDTO:
        vacancy = await self._get(vacancy_id)
        now = utcnow()
        fields = data.model_fields_set

        if data.status is not None:
            current = vacancy_state(vacancy, now)
            if not (
                data.status == current == VacancyState.ACTIVE
            ):  # уже на сайте — срок не продлеваем
                self._schedule(vacancy, data.status, data.publish_at, now)
        elif "publish_at" in fields:
            if vacancy_state(vacancy, now) != VacancyState.SCHEDULED:
                raise VacancyScheduleException(
                    "publish_at can be changed only for a scheduled vacancy; "
                    "send status=SCHEDULED to schedule it"
                )
            self._schedule(vacancy, VacancyState.SCHEDULED, data.publish_at, now)

        for name in FIELDS:
            if name in fields:
                setattr(vacancy, name, getattr(data, name))
        if data.translations is not None:
            self._apply_translations(vacancy, data.translations)
        vacancy.updated_by_id = user.id
        await self.db.commit()
        return await self.get_detail(vacancy_id)

    async def delete(self, vacancy_id: int) -> None:
        vacancy = await self._get(vacancy_id)
        await self.db.session.delete(vacancy)
        await self.db.commit()

    # ---------- внутреннее ----------

    @staticmethod
    def _schedule(
        vacancy: VacancyORM, state: VacancyState, publish_at: datetime | None, now: datetime
    ) -> None:
        if state == VacancyState.DRAFT:
            vacancy.status = VacancyStatus.DRAFT
            vacancy.publish_at = vacancy.expires_at = None
            return
        if state == VacancyState.ARCHIVED:
            if vacancy_state(vacancy, now) != VacancyState.ACTIVE:
                raise VacancyScheduleException(
                    "Only a vacancy that is on the website can be archived", field="status"
                )
            vacancy.expires_at = now
            return
        if state == VacancyState.ACTIVE:
            start = now
        else:
            if publish_at is None:
                raise VacancyScheduleException("publish_at is required for a scheduled vacancy")
            if publish_at <= now:
                raise VacancyScheduleException(
                    "publish_at must be in the future; use status ACTIVE to publish now"
                )
            start = publish_at
        vacancy.status = VacancyStatus.PUBLISHED
        vacancy.publish_at = start
        vacancy.expires_at = start + ACTIVE_PERIOD

    @staticmethod
    def _apply_translations(vacancy: VacancyORM, items: list[VacancyTranslationDTO]) -> None:
        """Переданный список заменяет переводы; строки обновляются по языку на месте."""
        by_language = {t.language: t for t in vacancy.translations}
        wanted = {item.language for item in items}
        for translation in list(vacancy.translations):
            if translation.language not in wanted:
                vacancy.translations.remove(translation)
        for item in items:
            existing = by_language.get(item.language)
            if existing is None:
                vacancy.translations.append(
                    VacancyTranslationORM(
                        language=item.language, title=item.title, description=item.description
                    )
                )
            else:
                existing.title, existing.description = item.title, item.description

    async def _get(self, vacancy_id: int) -> VacancyORM:
        vacancy = await self.db.vacancy.get_orm(vacancy_id)
        if vacancy is None:
            raise VacancyNotFoundException()
        return vacancy
