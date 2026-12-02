"""Заявки «Bizga qo'shiling» со страницы «Yangi avlod tadbirkorlari» на сайте."""

from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database import Base, TimestampMixin
from src.yangi_avlod.enums import JoinRequestStatus

if TYPE_CHECKING:
    from src.account.models.user_model import UserORM


class YangiAvlodRequestORM(TimestampMixin, Base):
    __tablename__ = "yangi_avlod_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    phone: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    about_self: Mapped[str] = mapped_column(Text, nullable=False)
    about_business: Mapped[str] = mapped_column(Text, nullable=False)
    # Язык сайта, с которого пришла заявка (uz / ru / en).
    language: Mapped[str | None] = mapped_column(String(5))
    status: Mapped[str] = mapped_column(
        String(20), default=JoinRequestStatus.NEW, nullable=False, index=True
    )
    # Заметка сотрудника маркетинга (итог звонка и т. п.).
    note: Mapped[str | None] = mapped_column(Text)
    updated_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    updated_by: Mapped["UserORM | None"] = relationship(
        foreign_keys=[updated_by_id], lazy="selectin"
    )

    def __str__(self) -> str:
        return f"{self.full_name} ({self.phone})"
