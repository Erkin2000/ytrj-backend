"""Кадры: отделы, должности, сотрудники (штат и ГПД), паспорт (зашифрован), файлы, журнал.

Объективка (образование, опыт, языки) и обязанности — JSONB-списки в карточке сотрудника:
по ним не ищут, они всегда читаются и пишутся целиком вместе с портфолио.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.account.models.user_model import Gender
from src.database import Base, TimestampMixin
from src.hr.enums import EmployeeFileCategory, EmployeeKind, EmployeeStatus, HrAuditAction

if TYPE_CHECKING:
    from src.account.models.user_model import UserORM
    from src.act.models.act_model import ContractORM


class HrDepartmentORM(TimestampMixin, Base):
    __tablename__ = "hr_departments"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("hr_departments.id", ondelete="RESTRICT"), index=True
    )
    head_employee_id: Mapped[int | None] = mapped_column(
        ForeignKey("hr_employees.id", ondelete="SET NULL", use_alter=True)
    )
    verifix_division_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    def __str__(self) -> str:
        return self.name


class HrPositionORM(TimestampMixin, Base):
    __tablename__ = "hr_positions"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    department_id: Mapped[int | None] = mapped_column(
        ForeignKey("hr_departments.id", ondelete="SET NULL"), index=True
    )
    verifix_job_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)

    department: Mapped["HrDepartmentORM | None"] = relationship(lazy="selectin")

    def __str__(self) -> str:
        return self.name


class HrEmployeeORM(TimestampMixin, Base):
    __tablename__ = "hr_employees"

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[EmployeeKind] = mapped_column(
        Enum(EmployeeKind, name="hr_employee_kind"), nullable=False, index=True
    )
    status: Mapped[EmployeeStatus] = mapped_column(
        Enum(EmployeeStatus, name="hr_employee_status"),
        default=EmployeeStatus.ACTIVE,
        nullable=False,
        index=True,
    )
    # Учётная запись для входа на staff.yoshlarfondi.uz (одна карточка — один пользователь).
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), unique=True
    )
    full_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    pinfl: Mapped[str | None] = mapped_column(String(14), unique=True)
    inn: Mapped[str | None] = mapped_column(String(20))
    phone: Mapped[str | None] = mapped_column(String(20))
    email: Mapped[str | None] = mapped_column(String(255))
    birth_date: Mapped[date | None] = mapped_column(Date)
    gender: Mapped[Gender | None] = mapped_column(Enum(Gender, name="gender", create_type=False))
    address: Mapped[str | None] = mapped_column(String(500))

    department_id: Mapped[int | None] = mapped_column(
        ForeignKey("hr_departments.id", ondelete="SET NULL"), index=True
    )
    position_id: Mapped[int | None] = mapped_column(
        ForeignKey("hr_positions.id", ondelete="SET NULL"), index=True
    )
    hire_date: Mapped[date | None] = mapped_column(Date)
    dismissal_date: Mapped[date | None] = mapped_column(Date)
    salary: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    # Ставка (1.0 — полная, 0.5 — полставки).
    rate: Mapped[Decimal | None] = mapped_column(Numeric(4, 2))
    # Специалист ГПД: договор из модуля актов (contracts).
    contract_id: Mapped[int | None] = mapped_column(ForeignKey("contracts.id", ondelete="SET NULL"))
    verifix_employee_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)

    photo_path: Mapped[str | None] = mapped_column(String(500))
    # Объективка: [{institution, specialty, degree, start_year, end_year}], [...], [...].
    education: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    experience: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    languages: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    # Перечень выполняемых работ / обязанностей: список строк.
    duties: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    notes: Mapped[str | None] = mapped_column(Text)

    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    department: Mapped["HrDepartmentORM | None"] = relationship(
        foreign_keys=[department_id], lazy="selectin"
    )
    position: Mapped["HrPositionORM | None"] = relationship(lazy="selectin")
    user: Mapped["UserORM | None"] = relationship(foreign_keys=[user_id], lazy="selectin")
    contract: Mapped["ContractORM | None"] = relationship(lazy="selectin")
    passport: Mapped["HrEmployeePassportORM | None"] = relationship(
        back_populates="employee", cascade="all, delete-orphan", uselist=False, lazy="selectin"
    )
    files: Mapped[list["HrEmployeeFileORM"]] = relationship(
        back_populates="employee",
        cascade="all, delete-orphan",
        order_by="HrEmployeeFileORM.id",
        lazy="selectin",
    )
    created_by: Mapped["UserORM | None"] = relationship(
        foreign_keys=[created_by_id], lazy="selectin"
    )
    updated_by: Mapped["UserORM | None"] = relationship(
        foreign_keys=[updated_by_id], lazy="selectin"
    )

    def __str__(self) -> str:
        return self.full_name


class HrEmployeePassportORM(TimestampMixin, Base):
    """Паспорт: серия/номер, кем и когда выдан — шифр Fernet (HR_ENCRYPTION_KEY).
    Срок действия открыт — по нему напоминают об истечении."""

    __tablename__ = "hr_employee_passports"

    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(
        ForeignKey("hr_employees.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    series_number_enc: Mapped[str | None] = mapped_column(Text)
    issued_by_enc: Mapped[str | None] = mapped_column(Text)
    issued_on_enc: Mapped[str | None] = mapped_column(Text)
    expires_on: Mapped[date | None] = mapped_column(Date)

    employee: Mapped["HrEmployeeORM"] = relationship(back_populates="passport")


class HrEmployeeFileORM(Base):
    __tablename__ = "hr_employee_files"

    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(
        ForeignKey("hr_employees.id", ondelete="CASCADE"), nullable=False, index=True
    )
    category: Mapped[EmployeeFileCategory] = mapped_column(
        Enum(EmployeeFileCategory, name="hr_file_category"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    uploaded_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    employee: Mapped["HrEmployeeORM"] = relationship(back_populates="files")
    uploaded_by: Mapped["UserORM | None"] = relationship(lazy="selectin")


class HrAuditLogORM(Base):
    """Кто и когда смотрел паспорт, скачивал файлы, менял карточки сотрудников."""

    __tablename__ = "hr_audit_log"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    action: Mapped[HrAuditAction] = mapped_column(
        Enum(HrAuditAction, name="hr_audit_action"), nullable=False
    )
    entity: Mapped[str] = mapped_column(String(50), nullable=False)
    entity_id: Mapped[int | None] = mapped_column(Integer, index=True)
    details: Mapped[str | None] = mapped_column(String(500))
    ip: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

    user: Mapped["UserORM | None"] = relationship(lazy="selectin")
