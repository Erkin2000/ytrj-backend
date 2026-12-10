"""Настройки модуля задач: всё, что раньше было зашито в коде. Значения по умолчанию —
прежнее поведение, поэтому пустая таблица ничего не меняет."""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.application.schemas.application_schema import ActorDTO
from src.task.enums import NotificationType, TaskPriority


class CalendarDay(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: date
    name: str | None = Field(None, max_length=120)


class TaskCalendarSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    workdays: list[int] = Field(
        default_factory=lambda: [0, 1, 2, 3, 4],
        description="Рабочие дни недели: 0 — понедельник … 6 — воскресенье.",
    )
    holidays: list[CalendarDay] = Field(
        default_factory=list, max_length=366, description="Нерабочие дни (праздники)."
    )
    extra_workdays: list[CalendarDay] = Field(
        default_factory=list,
        max_length=366,
        description="Рабочие дни сверх недели (перенесённые выходные).",
    )

    @model_validator(mode="after")
    def _check(self) -> "TaskCalendarSettings":
        if any(d < 0 or d > 6 for d in self.workdays):
            raise ValueError("День недели — от 0 до 6")
        self.workdays = sorted(set(self.workdays))
        if not self.workdays and not self.extra_workdays:
            raise ValueError("Нужен хотя бы один рабочий день")
        self.holidays = sorted({d.date: d for d in self.holidays}.values(), key=lambda d: d.date)
        self.extra_workdays = sorted(
            {d.date: d for d in self.extra_workdays}.values(), key=lambda d: d.date
        )
        if {d.date for d in self.holidays} & {d.date for d in self.extra_workdays}:
            raise ValueError("День не может быть и праздником, и рабочим")
        return self


class TaskReminderSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = Field(True, description="Все напоминания планировщика.")
    deadline_enabled: bool = Field(True, description="«Срок скоро» исполнителю.")
    deadline_hour: int = Field(9, ge=0, le=23, description="С какого часа (Ташкент).")
    due_soon_days: int = Field(1, ge=0, le=14, description="За сколько дней до срока.")
    overdue_enabled: bool = Field(True, description="«Просрочено» каждый рабочий день.")
    report_enabled: bool = Field(True, description="«Напишите отчёт».")
    report_hour: int = Field(17, ge=0, le=23, description="С какого часа (Ташкент).")


class TaskReportSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    required: bool = Field(True, description="Ежедневный отчёт обязателен.")
    editable_days: int = Field(
        3, ge=0, le=30, description="За сколько прошедших дней (календарных) можно написать отчёт."
    )
    require_plan: bool = Field(False, description="«План на завтра» обязателен.")
    require_hours: bool = Field(False, description="Часы работы обязательны.")
    exempt_user_ids: list[int] = Field(
        default_factory=list, max_length=500, description="Кто освобождён от отчёта."
    )


class TaskRuleSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    default_priority: TaskPriority = TaskPriority.MEDIUM
    require_due_date: bool = Field(False, description="Срок обязателен у новой задачи.")
    require_result_note: bool = Field(False, description="Комментарий при сдаче обязателен.")
    require_accept_comment: bool = Field(False, description="Комментарий к оценке обязателен.")
    max_open_per_assignee: int = Field(
        0, ge=0, le=500, description="Лимит открытых задач на исполнителя; 0 — без лимита."
    )
    return_penalty: int = Field(
        10,
        ge=0,
        le=100,
        description="Сколько баллов снять с оценки за каждый возврат руководителем.",
    )
    not_done_penalty: int = Field(
        20, ge=0, le=100, description="Сколько баллов снять с оценки за каждое «не выполнено»."
    )
    head_user_ids: list[int] = Field(
        default_factory=list,
        max_length=50,
        description=(
            "Руководители (rahbar): их отказ — «Rahbar qaytardi». Остальные с tasks.reject "
            "отказывают от своего имени или от имени руководителя."
        ),
    )

    def penalty(self, rework_count: int, fail_count: int) -> int:
        """Сколько снять с оценки при приёмке, до ограничения самой оценкой."""
        return rework_count * self.return_penalty + fail_count * self.not_done_penalty


class TaskKpiSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quality: int = Field(60, ge=0, le=100, description="Вес качества (оценки), %.")
    on_time: int = Field(20, ge=0, le=100, description="Вес сдачи в срок, %.")
    reports: int = Field(20, ge=0, le=100, description="Вес дисциплины отчётов, %.")
    overdue_limit: int = Field(20, ge=1, le=200, description="Сколько просрочек в дашборде.")

    @model_validator(mode="after")
    def _sum(self) -> "TaskKpiSettings":
        if self.quality + self.on_time + self.reports != 100:
            raise ValueError("Сумма весов KPI должна быть 100")
        return self

    def weights(self) -> dict[str, float]:
        return {
            "quality": self.quality / 100,
            "on_time": self.on_time / 100,
            "reports": self.reports / 100,
        }


class TaskBoardSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    done_days: int = Field(30, ge=1, le=365, description="Сколько дней «Готово» видно на доске.")
    column_limit: int = Field(200, ge=20, le=1000, description="Карточек в колонке.")


class TaskSettingsDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    calendar: TaskCalendarSettings = Field(default_factory=TaskCalendarSettings)
    reminders: TaskReminderSettings = Field(default_factory=TaskReminderSettings)
    reports: TaskReportSettings = Field(default_factory=TaskReportSettings)
    tasks: TaskRuleSettings = Field(default_factory=TaskRuleSettings)
    kpi: TaskKpiSettings = Field(default_factory=TaskKpiSettings)
    board: TaskBoardSettings = Field(default_factory=TaskBoardSettings)
    disabled_notifications: list[NotificationType] = Field(
        default_factory=list, description="Типы уведомлений, которые не отправляются."
    )

    @model_validator(mode="after")
    def _unique(self) -> "TaskSettingsDTO":
        self.disabled_notifications = sorted(set(self.disabled_notifications))
        self.reports.exempt_user_ids = sorted(set(self.reports.exempt_user_ids))
        self.tasks.head_user_ids = sorted(set(self.tasks.head_user_ids))
        return self


class TaskSettingsViewDTO(TaskSettingsDTO):
    """Ответ GET/PUT: настройки и, для формы, имена освобождённых от отчёта."""

    model_config = ConfigDict(extra="ignore")

    exempt_users: list[ActorDTO] = Field(default_factory=list)
    head_users: list[ActorDTO] = Field(default_factory=list)
    updated_at: datetime | None = None
    updated_by: ActorDTO | None = None
