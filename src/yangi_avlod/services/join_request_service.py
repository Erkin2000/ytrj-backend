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
        repo = self.db.yangi_avlod
        existing = await repo.find_recent_new(data.phone, datetime.now(UTC) - DUPLICATE_WINDOW)
        if existing:
            existing.full_name = data.full_name
            existing.about_self = data.about_self
            existing.about_business = data.about_business
            existing.language = data.language or existing.language
        else:
            self.db.session.add(
                YangiAvlodRequestORM(
                    full_name=data.full_name,
                    phone=data.phone,
                    about_self=data.about_self,
                    about_business=data.about_business,
                    language=data.language,
                    status=JoinRequestStatus.NEW,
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
