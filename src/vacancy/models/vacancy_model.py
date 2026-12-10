"""Вакансии Фонда на сайте («Boʻsh ish oʻrinlari»).

Название и описание — в таблице переводов: узбекский обязателен, ru / en — по желанию
(сайт показывает узбекский, если перевода нет). Вакансия видна на сайте, когда
status=PUBLISHED и наступило `publish_at`; через 5 дней (`expires_at`) уходит в архив.
"""

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database import Base, TimestampMixin
from src.product.enums import Language
from src.product.models.product_model import LanguageType
from src.vacancy.enums import VacancyStatus

if TYPE_CHECKING:
    from src.account.models.user_model import UserORM


class VacancyORM(TimestampMixin, Base):
    __tablename__ = "vacancies"

    id: Mapped[int] = mapped_column(primary_key=True)
    status: Mapped[str] = mapped_column(
        String(20), default=VacancyStatus.DRAFT, nullable=False, index=True
    )
    # Для черновика оба NULL; expires_at = publish_at + 5 дней (или раньше — сняли вручную).
    publish_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)

    department: Mapped[str | None] = mapped_column(String(255))
    location: Mapped[str | None] = mapped_column(String(255))
    employment_type: Mapped[str | None] = mapped_column(String(20))
    salary: Mapped[str | None] = mapped_column(String(255))
    contact_phone: Mapped[str | None] = mapped_column(String(32))
    contact_email: Mapped[str | None] = mapped_column(String(255))
    apply_url: Mapped[str | None] = mapped_column(String(500))

    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    translations: Mapped[list["VacancyTranslationORM"]] = relationship(
        back_populates="vacancy",
        cascade="all, delete-orphan",
        order_by="VacancyTranslationORM.language",
        lazy="selectin",
    )
    created_by: Mapped["UserORM | None"] = relationship(
        foreign_keys=[created_by_id], lazy="selectin"
    )
    updated_by: Mapped["UserORM | None"] = relationship(
        foreign_keys=[updated_by_id], lazy="selectin"
    )

    def __str__(self) -> str:
        for t in self.translations:
            if t.language == Language.UZ:
                return t.title
        return self.translations[0].title if self.translations else f"Vacancy #{self.id}"


class VacancyTranslationORM(Base):
    __tablename__ = "vacancy_translations"
    __table_args__ = (UniqueConstraint("vacancy_id", "language"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    vacancy_id: Mapped[int] = mapped_column(
        ForeignKey("vacancies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    language: Mapped[Language] = mapped_column(LanguageType, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)

    vacancy: Mapped["VacancyORM"] = relationship(back_populates="translations")
