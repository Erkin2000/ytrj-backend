"""Заявки «Bizga qo'shiling» со страницы «Yangi avlod tadbirkorlari» на сайте."""

from datetime import date
from typing import TYPE_CHECKING

from sqlalchemy import Date, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database import Base, TimestampMixin
from src.yangi_avlod.enums import JoinRequestStatus

if TYPE_CHECKING:
    from src.account.models.user_model import UserORM


class YangiAvlodRequestORM(TimestampMixin, Base):
    """Анкета участника. Поля анкеты, кроме Ф.И.О., телефона и описания, могут быть
    пустыми только у заявок, пришедших со старой формы (до 2026-12-05): у тех вместо
    них заполнено `about_self`."""

    __tablename__ = "yangi_avlod_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    birth_date: Mapped[date | None] = mapped_column(Date)
    gender: Mapped[str | None] = mapped_column(String(10))
    phone: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    region: Mapped[str | None] = mapped_column(String(20), index=True)
    business_name: Mapped[str | None] = mapped_column(String(200))
    business_role: Mapped[str | None] = mapped_column(String(20))
    business_role_other: Mapped[str | None] = mapped_column(String(100))
    activity_field: Mapped[str | None] = mapped_column(String(200))
    product_description: Mapped[str] = mapped_column(Text, nullable=False)
    business_form: Mapped[str | None] = mapped_column(String(20))
    business_form_other: Mapped[str | None] = mapped_column(String(100))
    # Старая форма: «о себе». В новой анкете не заполняется.
    about_self: Mapped[str | None] = mapped_column(Text)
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
