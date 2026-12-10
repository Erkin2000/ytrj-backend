from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database import Base

if TYPE_CHECKING:
    from src.account.models.user_model import UserORM


class ImpersonationSessionORM(Base):
    """Вход Super Admin под другим пользователем: журнал и живая сессия.

    Токены такой сессии несут claim `imp` = id строки. Сессия действует, пока
    `ended_at` пуст и не наступил `expires_at`; завершение отзывает её refresh-токены.
    Строка остаётся в журнале и после удаления пользователей (FK — SET NULL).
    """

    __tablename__ = "impersonation_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    admin_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    target_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    # Имена на момент входа: журнал читается и после удаления пользователя.
    admin_name: Mapped[str] = mapped_column(String(255), nullable=False)
    target_name: Mapped[str] = mapped_column(String(255), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
    user_agent: Mapped[str | None] = mapped_column(String(512))
    ip_address: Mapped[str | None] = mapped_column(String(64))
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    admin: Mapped["UserORM | None"] = relationship(foreign_keys=[admin_id])
    target: Mapped["UserORM | None"] = relationship(foreign_keys=[target_id])
