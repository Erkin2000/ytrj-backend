"""Доступ к данным интеграции: полная загрузка заявок, keyset-выборка list, надгробия."""

from datetime import UTC, datetime

from sqlalchemy import select, tuple_
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.application.models.answer_model import ApplicationFieldFileORM
from src.application.models.application_model import ApplicationORM
from src.application.models.council_assignment_model import CouncilAssignmentORM
from src.application.models.demand_document_model import DemandDocumentORM
from src.application.models.document_model import ApplicationDocumentORM
from src.application.models.photo_model import ApplicationPhotoORM
from src.bulletin.models.bulletin_model import BulletinORM
from src.product.models.product_model import (
    ProductFieldORM,
    ProductORM,
    ProductStageORM,
)
from src.yia.models import YiaApplicationTombstoneORM
from src.yia.serializer import serialize_application, tombstone_payload

A = ApplicationORM


def _load_options():
    return (
        selectinload(A.applicant),
        selectinload(A.bank),
        selectinload(A.product).selectinload(ProductORM.category),
        selectinload(A.product)
        .selectinload(ProductORM.stages)
        .selectinload(ProductStageORM.fields)
        .selectinload(ProductFieldORM.options),
        selectinload(A.field_values),
        selectinload(A.field_files),
        selectinload(A.documents),
        selectinload(A.photos),
        selectinload(A.founders),
        selectinload(A.status_history),
        selectinload(A.scoring_attempts),
        selectinload(A.council_assignments).selectinload(CouncilAssignmentORM.assigned_by),
        selectinload(A.demand_document),
        selectinload(A.resource_allocation),
        selectinload(A.bank_accepted_by),
        selectinload(A.bank_decided_by),
        selectinload(A.sent_to_council_by),
    )


class YiaApplicationRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def _bulletins(self, application_ids: list[int]) -> dict[int, list[BulletinORM]]:
        if not application_ids:
            return {}
        rows = await self.session.scalars(
            select(BulletinORM)
            .options(selectinload(BulletinORM.signatures))
            .where(BulletinORM.application_id.in_(application_ids))
            .order_by(BulletinORM.id)
        )
        result: dict[int, list[BulletinORM]] = {}
        for bulletin in rows:
            result.setdefault(bulletin.application_id, []).append(bulletin)
        return result

    async def serialize(self, applications: list[ApplicationORM]) -> list[dict]:
        bulletins = await self._bulletins([a.id for a in applications])
        return [serialize_application(a, bulletins.get(a.id, [])) for a in applications]

    async def load(self, application_id: int) -> ApplicationORM | None:
        return await self.session.scalar(
            select(A).options(*_load_options()).where(A.id == application_id)
        )

    async def get_payload(self, application_id: int) -> dict | None:
        """Текущий объект заявки; удалённая — её надгробие; неизвестная — None."""
        application = await self.load(application_id)
        if application is not None:
            return (await self.serialize([application]))[0]
        tombstone = await self.session.get(YiaApplicationTombstoneORM, application_id)
        return tombstone.payload if tombstone is not None else None

    # ---------- list: keyset по (updated_at, id) ----------

    async def page(
        self,
        limit: int,
        after: tuple[datetime, int] | None = None,
        updated_from: datetime | None = None,
    ) -> tuple[list[dict], tuple[datetime, int] | None]:
        """Страница объединения заявок и надгробий в порядке (updated_at, id).

        Из каждого источника берётся limit + 1 строк по одному и тому же условию,
        затем они сливаются: так страница корректна, даже если границу делят
        заявка и надгробие. Возвращает (объекты, ключ последнего) — ключ None,
        если страница последняя."""
        T = YiaApplicationTombstoneORM

        app_stmt = select(A).options(*_load_options())
        tomb_stmt = select(T)
        if after is not None:
            app_stmt = app_stmt.where(tuple_(A.updated_at, A.id) > tuple_(*after))
            tomb_stmt = tomb_stmt.where(tuple_(T.updated_at, T.application_id) > tuple_(*after))
        elif updated_from is not None:
            app_stmt = app_stmt.where(A.updated_at >= updated_from)
            tomb_stmt = tomb_stmt.where(T.updated_at >= updated_from)

        applications = list(
            await self.session.scalars(app_stmt.order_by(A.updated_at, A.id).limit(limit + 1))
        )
        tombstones = list(
            await self.session.scalars(
                tomb_stmt.order_by(T.updated_at, T.application_id).limit(limit + 1)
            )
        )

        rows: list[tuple[tuple[datetime, int], object]] = [
            ((a.updated_at, a.id), a) for a in applications
        ] + [((t.updated_at, t.application_id), t) for t in tombstones]
        rows.sort(key=lambda row: row[0])
        has_more = len(rows) > limit
        rows = rows[:limit]

        serialized = iter(await self.serialize([o for _, o in rows if isinstance(o, A)]))
        items = [
            next(serialized) if isinstance(obj, A) else obj.payload  # type: ignore[union-attr]
            for _, obj in rows
        ]
        last_key = rows[-1][0] if has_more and rows else None
        return items, last_key

    # ---------- удаление ----------

    async def record_tombstone(self, application_id: int) -> None:
        """Сохраняет последнюю версию заявки перед её физическим удалением. Вызывается
        в той же транзакции, что и удаление: откат удаления откатывает и надгробие.
        Триггер БД ставит надгробие в очередь push."""
        payload = await self.get_payload(application_id)
        if payload is None:
            return
        deleted_at = datetime.now(UTC)
        payload = tombstone_payload(payload, deleted_at)
        stmt = pg_insert(YiaApplicationTombstoneORM).values(
            application_id=application_id, updated_at=deleted_at, payload=payload
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=[YiaApplicationTombstoneORM.application_id],
            set_={"updated_at": deleted_at, "payload": payload},
        )
        await self.session.execute(stmt)

    # ---------- файлы ----------

    async def find_file(
        self, application_id: int, attachment_id: str
    ) -> tuple[str, str, str | None] | None:
        """(путь на диске относительно корня хранилища, имя, MIME) файла заявки по id
        из attachments[] (``<вид>-<id>``) или None."""
        kind, _, raw_id = attachment_id.partition("-")
        if not raw_id.isdigit():
            return None
        file_id = int(raw_id)
        model = FILE_MODELS.get(kind)
        if model is None:
            return None
        obj = await self.session.get(model, file_id)
        if obj is None or obj.application_id != application_id:
            return None
        if kind == "demand":
            if not obj.file_path:
                return None
            return obj.file_path, f"{obj.number}.pdf", "application/pdf"
        if kind == "bulletin":
            if not obj.file_path:
                return None
            return obj.file_path, obj.file_name or f"bulletin-{obj.id}", obj.file_content_type
        return obj.storage_path, obj.file_name, obj.content_type


FILE_MODELS = {
    "field": ApplicationFieldFileORM,
    "document": ApplicationDocumentORM,
    "photo": ApplicationPhotoORM,
    "demand": DemandDocumentORM,
    "bulletin": BulletinORM,
}
