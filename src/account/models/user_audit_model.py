"""Журнал действий с учётными записями: создание, правка, роль, статус, удаление, слияние."""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from src.database import Base


class UserAuditAction(StrEnum):
    CREATE = "CREATE"
    UPDATE = "UPDATE"
    ROLE = "ROLE"
    STATUS = "STATUS"
    DELETE = "DELETE"
    MERGE = "MERGE"


class UserAuditLogORM(Base):
    __tablename__ = "user_audit_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    actor_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    # Без внешнего ключа: запись остаётся после удаления или слияния учётки.
    target_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    target_username: Mapped[str | None] = mapped_column(String(100))
    action: Mapped[str] = mapped_column(String(20), nullable=False)
    details: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
