"""Выписки казначейства по лицевым счетам Фонда («Информация о движении средств»).

Бухгалтер загружает выгрузки .xlsx/.xlsm; каждая строка выписки — операция с ID казначейства.
Повторная загрузка того же счёта заменяет операции с теми же ID, поэтому выписки за
пересекающиеся периоды не задваивают суммы. Строка с несколькими статьями расходов
хранится по одной записи на статью (`line_no`).
"""

from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    Date,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database import Base, TimestampMixin

if TYPE_CHECKING:
    from src.account.models.user_model import UserORM


class TreasuryAccountORM(TimestampMixin, Base):
    __tablename__ = "treasury_accounts"

    # 27-значный номер лицевого счёта; 7–9 цифры — код валюты (860 сум, 840 доллар)
    account_number: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)


class TreasuryStatementORM(TimestampMixin, Base):
    __tablename__ = "treasury_statements"

    id: Mapped[int] = mapped_column(primary_key=True)
    account_number: Mapped[str] = mapped_column(
        ForeignKey("treasury_accounts.account_number", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    period_from: Mapped[date | None] = mapped_column(Date)
    period_to: Mapped[date | None] = mapped_column(Date)
    rows_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    uploaded_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    account: Mapped["TreasuryAccountORM"] = relationship(lazy="selectin")
    uploaded_by: Mapped["UserORM | None"] = relationship(lazy="selectin")


class TreasuryTransactionORM(Base):
    __tablename__ = "treasury_transactions"
    __table_args__ = (UniqueConstraint("account_number", "external_id", "line_no"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    statement_id: Mapped[int] = mapped_column(
        ForeignKey("treasury_statements.id", ondelete="CASCADE"), nullable=False, index=True
    )
    account_number: Mapped[str] = mapped_column(
        ForeignKey("treasury_accounts.account_number", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    external_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    line_no: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    op_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    doc_no: Mapped[str | None] = mapped_column(String(64))
    # receipt / payment / return («Вид» в выписке), direction — in / out для счёта
    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    direction: Mapped[str] = mapped_column(String(3), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)

    category: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    budget_code: Mapped[str | None] = mapped_column(String(16))
    counterparty: Mapped[str | None] = mapped_column(String(255))
    counterparty_inn: Mapped[str | None] = mapped_column(String(16))
    bank: Mapped[str | None] = mapped_column(String(64))
    contract_ref: Mapped[str | None] = mapped_column(String(32))
    payer: Mapped[str | None] = mapped_column(Text)
    recipient: Mapped[str | None] = mapped_column(Text)
    details: Mapped[str | None] = mapped_column(Text)

    account: Mapped["TreasuryAccountORM"] = relationship(lazy="selectin")
