"""Задачи, чек-лист, комментарии, файлы, журнал; проекты; ежедневные отчёты; уведомления.

Участники задачи — пользователи платформы (users): постановщик, исполнитель, проверяющий.
Просрочка не хранится: срок прошёл, а задача не DONE/CANCELLED.
"""

from datetime import date, datetime, time
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    Time,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database import Base, TimestampMixin

if TYPE_CHECKING:
    from src.account.models.user_model import UserORM
    from src.hr.models.hr_model import HrDepartmentORM

USER_FK = "users.id"


def _created_at() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class TaskProjectORM(TimestampMixin, Base):
    __tablename__ = "task_projects"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    # Цвет метки на доске: имя тона интерфейса (blue, green, ...).
    color: Mapped[str] = mapped_column(String(20), nullable=False, default="blue")
    archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey(USER_FK, ondelete="SET NULL"))


class TaskORM(TimestampMixin, Base):
    __tablename__ = "tasks"
    __table_args__ = (
        Index("ix_tasks_assignee_status", "assignee_id", "status"),
        Index("ix_tasks_reviewer_status", "reviewer_id", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    priority: Mapped[str] = mapped_column(String(20), nullable=False)

    creator_id: Mapped[int | None] = mapped_column(
        ForeignKey(USER_FK, ondelete="SET NULL"), index=True
    )
    assignee_id: Mapped[int] = mapped_column(
        ForeignKey(USER_FK, ondelete="CASCADE"), nullable=False
    )
    # Нет проверяющего — оценивает любой с tasks.approve.
    reviewer_id: Mapped[int | None] = mapped_column(ForeignKey(USER_FK, ondelete="SET NULL"))
    project_id: Mapped[int | None] = mapped_column(
        ForeignKey("task_projects.id", ondelete="SET NULL"), index=True
    )
    # Задача отделу: отвечает глава отдела (он исполнитель, пока не передаст сотруднику),
    # и он видит задачу и может передать её другому сотруднику отдела.
    department_id: Mapped[int | None] = mapped_column(
        ForeignKey("hr_departments.id", ondelete="SET NULL"), index=True
    )
    labels: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")

    start_date: Mapped[date | None] = mapped_column(Date)
    due_date: Mapped[date | None] = mapped_column(Date, index=True)
    # Время срока по Ташкенту; нет — срок до конца дня due_date.
    due_time: Mapped[time | None] = mapped_column(Time)
    progress: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    # Порядок карточки в колонке доски (меньше — выше).
    position: Mapped[float] = mapped_column(Float, nullable=False, default=0)

    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    result_note: Mapped[str | None] = mapped_column(Text)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    on_time: Mapped[bool | None] = mapped_column(Boolean)
    score: Mapped[int | None] = mapped_column(SmallInteger)
    review_comment: Mapped[str | None] = mapped_column(Text)
    reviewed_by_id: Mapped[int | None] = mapped_column(ForeignKey(USER_FK, ondelete="SET NULL"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rework_count: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    # Сколько раз проверка закончилась «не выполнено» (задача тоже вернулась исполнителю).
    fail_count: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, default=0, server_default="0"
    )
    # Итог последней проверки: GOOD / RETURNED / NOT_DONE (ReviewOutcome).
    review_outcome: Mapped[str | None] = mapped_column(String(20))
    # Сколько баллов снято с оценки при приёмке (за возвраты и «не выполнено»).
    score_penalty: Mapped[int | None] = mapped_column(SmallInteger)
    # Кто вернул с проверки последним: HEAD (руководитель) / CHECKER (ReturnSource),
    # и было ли это от имени руководителя («Rahbar nomidan»).
    return_source: Mapped[str | None] = mapped_column(String(20))
    returned_on_behalf: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )

    creator: Mapped["UserORM | None"] = relationship(foreign_keys=[creator_id], lazy="selectin")
    assignee: Mapped["UserORM"] = relationship(foreign_keys=[assignee_id], lazy="selectin")
    reviewer: Mapped["UserORM | None"] = relationship(foreign_keys=[reviewer_id], lazy="selectin")
    reviewed_by: Mapped["UserORM | None"] = relationship(
        foreign_keys=[reviewed_by_id], lazy="selectin"
    )
    project: Mapped["TaskProjectORM | None"] = relationship(lazy="selectin")
    department: Mapped["HrDepartmentORM | None"] = relationship(lazy="selectin")
    checklist: Mapped[list["TaskChecklistItemORM"]] = relationship(
        back_populates="task",
        cascade="all, delete-orphan",
        order_by="TaskChecklistItemORM.position, TaskChecklistItemORM.id",
        lazy="selectin",
    )
    attachments: Mapped[list["TaskAttachmentORM"]] = relationship(
        back_populates="task",
        cascade="all, delete-orphan",
        order_by="TaskAttachmentORM.id",
        lazy="selectin",
    )

    @property
    def participant_ids(self) -> set[int]:
        return {i for i in (self.creator_id, self.assignee_id, self.reviewer_id) if i}


class TaskChecklistItemORM(Base):
    __tablename__ = "task_checklist_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(
        ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    text: Mapped[str] = mapped_column(String(500), nullable=False)
    done: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    task: Mapped["TaskORM"] = relationship(back_populates="checklist")


class TaskCommentORM(Base):
    __tablename__ = "task_comments"

    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(
        ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    author_id: Mapped[int | None] = mapped_column(ForeignKey(USER_FK, ondelete="SET NULL"))
    text: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = _created_at()

    author: Mapped["UserORM | None"] = relationship(lazy="selectin")


class TaskAttachmentORM(Base):
    __tablename__ = "task_attachments"

    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(
        ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    uploaded_by_id: Mapped[int | None] = mapped_column(ForeignKey(USER_FK, ondelete="SET NULL"))
    created_at: Mapped[datetime] = _created_at()

    task: Mapped["TaskORM"] = relationship(back_populates="attachments")
    uploaded_by: Mapped["UserORM | None"] = relationship(lazy="selectin")


class TaskEventORM(Base):
    """Журнал задачи: кто и что сделал (статусы, назначения, оценка, файлы)."""

    __tablename__ = "task_events"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    task_id: Mapped[int] = mapped_column(
        ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    actor_id: Mapped[int | None] = mapped_column(ForeignKey(USER_FK, ondelete="SET NULL"))
    type: Mapped[str] = mapped_column(String(30), nullable=False)
    data: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    created_at: Mapped[datetime] = _created_at()

    actor: Mapped["UserORM | None"] = relationship(lazy="selectin")


class DailyReportORM(TimestampMixin, Base):
    __tablename__ = "daily_reports"
    __table_args__ = (UniqueConstraint("user_id", "report_date"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey(USER_FK, ondelete="CASCADE"), nullable=False, index=True
    )
    report_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    done_text: Mapped[str] = mapped_column(Text, nullable=False)
    plan_text: Mapped[str | None] = mapped_column(Text)
    blockers: Mapped[str | None] = mapped_column(Text)
    hours: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))
    reviewer_comment: Mapped[str | None] = mapped_column(Text)
    rating: Mapped[int | None] = mapped_column(SmallInteger)
    rated_by_id: Mapped[int | None] = mapped_column(ForeignKey(USER_FK, ondelete="SET NULL"))
    rated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped["UserORM"] = relationship(foreign_keys=[user_id], lazy="selectin")
    rated_by: Mapped["UserORM | None"] = relationship(foreign_keys=[rated_by_id], lazy="selectin")
    items: Mapped[list["DailyReportItemORM"]] = relationship(
        back_populates="report",
        cascade="all, delete-orphan",
        order_by="DailyReportItemORM.id",
        lazy="selectin",
    )


class DailyReportItemORM(Base):
    """Задача, по которой работал в этот день: прогресс после и заметка."""

    __tablename__ = "daily_report_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    report_id: Mapped[int] = mapped_column(
        ForeignKey("daily_reports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    task_id: Mapped[int | None] = mapped_column(
        ForeignKey("tasks.id", ondelete="SET NULL"), index=True
    )
    # Название на момент отчёта: задачу могут удалить, а отчёт остаётся.
    task_title: Mapped[str] = mapped_column(String(255), nullable=False)
    progress: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    note: Mapped[str | None] = mapped_column(Text)
    submitted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    report: Mapped["DailyReportORM"] = relationship(back_populates="items")


class NotificationORM(Base):
    """Уведомление в админке (колокольчик). Текст строит интерфейс по `type` и `params`."""

    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_user_read", "user_id", "read_at"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey(USER_FK, ondelete="CASCADE"), nullable=False)
    type: Mapped[str] = mapped_column(String(40), nullable=False)
    params: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    # Ссылка внутри админки: /tasks?task=12, /tasks/reports ...
    link: Mapped[str | None] = mapped_column(String(255))
    # Ключ для напоминаний планировщика: одно и то же не шлём дважды.
    dedup_key: Mapped[str | None] = mapped_column(String(120), unique=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created_at()


class TaskSettingsORM(Base):
    """Одна строка (id=1): настройки модуля задач в JSONB, см. TaskSettingsDTO."""

    __tablename__ = "task_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    data: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    updated_by_id: Mapped[int | None] = mapped_column(ForeignKey(USER_FK, ondelete="SET NULL"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
