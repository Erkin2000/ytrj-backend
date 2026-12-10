"""Таблицы интеграции заявок с YIA Portal (YIA_ARIZALAR_API.md).

- ``yia_api_keys`` — ключи, с которыми портал читает list и файлы (хранится только SHA-256);
- ``yia_application_tombstones`` — последняя версия удалённой заявки (``is_deleted: true``):
  заявки удаляются из БД физически, а портал должен узнать об удалении;
- ``yia_application_push_queue`` — очередь push: строка на заявку, ставится триггером БД
  при любом изменении заявки (см. миграцию 2026_12_04_yia_applications_integration).
"""

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Index, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from src.database import Base


class YiaApiKeyORM(Base):
    __tablename__ = "yia_api_keys"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    # Первые символы ключа: чтобы отличать ключи в списке, не храня сам ключ.
    key_prefix: Mapped[str] = mapped_column(String(16), nullable=False)
    key_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    # Ротация: у старого ключа ставится срок, новый уже выдан — оба работают до срока.
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class YiaApplicationTombstoneORM(Base):
    __tablename__ = "yia_application_tombstones"
    __table_args__ = (
        Index("ix_yia_application_tombstones_updated_at_id", "updated_at", "application_id"),
    )

    # id удалённой заявки: id заявок не переиспользуются (последовательность PostgreSQL).
    application_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    # Время удаления; совпадает с payload["updated_at"].
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # Объект заявки (раздел 2 спецификации) с is_deleted=true.
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)


class YiaPushQueueORM(Base):
    __tablename__ = "yia_application_push_queue"
    __table_args__ = (Index("ix_yia_application_push_queue_next_attempt_at", "next_attempt_at"),)

    application_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    # Растёт при каждом изменении заявки: результат отправки применяется,
    # только если за время отправки заявка не менялась.
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    enqueued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    first_failure_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Аренда строки процессом, который сейчас её отправляет.
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_http_status: Mapped[int | None] = mapped_column(Integer)
    last_request_id: Mapped[str | None] = mapped_column(String(100))
    last_error: Mapped[str | None] = mapped_column(Text)
    # «Не отправлено»: попытки прекращены (24 часа ошибок, 400 или 403).
    # Портал всё равно получит заявку через list; новое изменение заявки снимает отметку.
    failed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
