from datetime import UTC, datetime, timedelta

from src.account.schemas.user_schema import CurrentUserDTO
from src.common.responses.exceptions import YangiAvlodRequestNotFoundException
from src.utils.base_service import BaseService
from src.yangi_avlod.enums import JoinRequestStatus
from src.yangi_avlod.models.join_request_model import YangiAvlodRequestORM
from src.yangi_avlod.repositories.join_request_rep import JoinRequestDataMapper
from src.yangi_avlod.schemas.join_request_schema import (
    JoinRequestCountsDTO,
    JoinRequestCreateDTO,
    JoinRequestDTO,
    JoinRequestFilterDTO,
    JoinRequestUpdateDTO,
)

# Повторная отправка с того же телефона в течение суток обновляет прежнюю заявку.
DUPLICATE_WINDOW = timedelta(hours=24)


class YangiAvlodService(BaseService):
    async def submit(self, data: JoinRequestCreateDTO) -> None:
        if data.website:  # заполнил скрытое поле — бот; отвечаем как обычно, но не сохраняем
            return
        fields = _request_fields(data)
        repo = self.db.yangi_avlod
        existing = await repo.find_recent_new(data.phone, datetime.now(UTC) - DUPLICATE_WINDOW)
        if existing:
            for name, value in fields.items():
                setattr(existing, name, value)
            existing.language = data.language or existing.language
        else:
            self.db.session.add(
                YangiAvlodRequestORM(
                    phone=data.phone,
                    language=data.language,
                    status=JoinRequestStatus.NEW,
                    **fields,
                )
            )
        await self.db.commit()

    async def get_page(
        self, filters: JoinRequestFilterDTO, page: int | None, per_page: int | None
    ) -> dict:
        return await self.db.yangi_avlod.get_page(filters, page, per_page or 20)

    async def get_counts(self) -> JoinRequestCountsDTO:
        counts = await self.db.yangi_avlod.count_by_status()
        by_status = {status.value: counts.get(status.value, 0) for status in JoinRequestStatus}
        return JoinRequestCountsDTO(total=sum(by_status.values()), **by_status)

    async def get_detail(self, request_id: int) -> JoinRequestDTO:
        return JoinRequestDataMapper.map_to_domain_entity(await self._get(request_id))

    async def update(
        self, user: CurrentUserDTO, request_id: int, data: JoinRequestUpdateDTO
    ) -> JoinRequestDTO:
        request = await self._get(request_id)
        changes = data.model_fields_set
        if data.status is not None:
            request.status = data.status
        if "note" in changes:
            request.note = data.note or None
        request.updated_by_id = user.id
        await self.db.commit()
        return await self.get_detail(request_id)

    async def delete(self, request_id: int) -> None:
        request = await self._get(request_id)
        await self.db.session.delete(request)
        await self.db.commit()

    async def _get(self, request_id: int) -> YangiAvlodRequestORM:
        request = await self.db.yangi_avlod.get_orm(request_id)
        if request is None:
            raise YangiAvlodRequestNotFoundException()
        return request


def _request_fields(data: JoinRequestCreateDTO) -> dict:
    """Поля анкеты для записи; старая форма даёт только Ф.И.О., «о себе» и описание."""
    if data.is_legacy:
        return {
            "full_name": data.full_name,
            "about_self": data.about_self,
            "product_description": data.about_business,
        }
    return {
        "full_name": data.full_name,
        "birth_date": data.birth_date,
        "gender": data.gender,
        "region": data.region,
        "business_name": data.business_name or None,
        "business_role": data.business_role,
        "business_role_other": _other(data.business_role, data.business_role_other),
        "activity_field": data.activity_field,
        "product_description": data.product_description,
        "business_form": data.business_form,
        "business_form_other": _other(data.business_form, data.business_form_other),
        "about_self": None,
    }


def _other(chosen: str | None, value: str | None) -> str | None:
    """Свой вариант хранится, только когда выбрано «Другое»."""
    return value or None if chosen == "OTHER" else None
