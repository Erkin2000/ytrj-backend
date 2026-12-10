from datetime import date, datetime, time
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints, field_validator, model_validator

from src.application.schemas.application_schema import ActorDTO
from src.task.enums import ReturnSource, ReviewOutcome, TaskPriority, TaskScope, TaskStatus

TitleStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=255)]
TextStr = Annotated[str, StringConstraints(strip_whitespace=True, max_length=20000)]
RequiredTextStr = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20000)
]
LabelStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
ItemStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
Percent = Annotated[int, Field(ge=0, le=100)]

PROJECT_COLORS = ("blue", "green", "orange", "red", "gray", "violet", "teal", "pink")


def unique_labels(labels: list[str]) -> list[str]:
    seen: dict[str, str] = {}
    for label in labels:
        seen.setdefault(label.lower(), label)
    return list(seen.values())


# ---------- люди ----------


class TaskPersonDTO(BaseModel):
    id: int
    full_name: str | None = None
    username: str
    position: str | None = Field(None, description="Должность из карточки в кадрах.")
    department: str | None = Field(None, description="Отдел из карточки в кадрах.")
    department_id: int | None = Field(None, description="ID отдела из карточки в кадрах.")


class TaskPeopleFilterDTO(BaseModel):
    search: str | None = Field(None, max_length=100, description="Ф.И.О. или логин.")
    department_id: int | None = Field(
        None, description="Только сотрудники этого отдела (с подотделами) и его глава."
    )


class TaskDepartmentShortDTO(BaseModel):
    id: int
    name: str


class TaskDepartmentDTO(TaskDepartmentShortDTO):
    """Отдел для постановки задачи: глава отвечает за задачу и раздаёт её сотрудникам."""

    parent_id: int | None = None
    head: TaskPersonDTO | None = Field(
        None, description="Глава отдела по кадрам; без него задачу отделу дать нельзя."
    )
    members: int = Field(description="Сотрудников с учётной записью в отделе и подотделах.")


# ---------- проекты ----------


class TaskProjectShortDTO(BaseModel):
    id: int
    name: str
    color: str


class TaskProjectDTO(TaskProjectShortDTO):
    description: str | None = None
    archived: bool
    open_tasks: int = Field(0, description="Открытых задач в проекте.")
    created_at: datetime


class TaskProjectCreateDTO(BaseModel):
    name: TitleStr
    description: TextStr | None = None
    color: str = Field("blue", description=f"Один из: {', '.join(PROJECT_COLORS)}.")

    @field_validator("color")
    @classmethod
    def check_color(cls, value: str) -> str:
        if value not in PROJECT_COLORS:
            raise ValueError(f"Цвет: {', '.join(PROJECT_COLORS)}")
        return value


class TaskProjectUpdateDTO(BaseModel):
    name: TitleStr | None = None
    description: TextStr | None = None
    color: str | None = None
    archived: bool | None = None

    @field_validator("color")
    @classmethod
    def check_color(cls, value: str | None) -> str | None:
        if value is not None and value not in PROJECT_COLORS:
            raise ValueError(f"Цвет: {', '.join(PROJECT_COLORS)}")
        return value


# ---------- задача: ввод ----------


class TaskCreateDTO(BaseModel):
    title: TitleStr
    description: TextStr | None = None
    priority: TaskPriority | None = Field(None, description="По умолчанию — из настроек задач.")
    assignee_id: int | None = Field(
        None, description="Исполнитель; по умолчанию — вы. Другому — нужно право tasks.create."
    )
    department_id: int | None = Field(
        None,
        description=(
            "Задача отделу: без `assignee_id` исполнителем становится глава отдела, и он "
            "может передать задачу сотруднику отдела. С `assignee_id` — тот должен быть из отдела."
        ),
    )
    reviewer_id: int | None = Field(
        None,
        description=(
            "Проверяющий. По умолчанию: постановщик, если задача другому; для своей — "
            "руководитель вашего отдела в кадрах. Нет никого — оценивает любой с tasks.approve."
        ),
    )
    project_id: int | None = None
    labels: list[LabelStr] = Field(default_factory=list, max_length=10)
    start_date: date | None = None
    due_date: date | None = None
    due_time: time | None = Field(
        None, description="Время срока (Ташкент); без него — до конца дня `due_date`."
    )
    checklist: list[ItemStr] = Field(default_factory=list, max_length=50)

    @field_validator("labels")
    @classmethod
    def check_labels(cls, value: list[str]) -> list[str]:
        return unique_labels(value)


class TaskUpdateDTO(BaseModel):
    """Переданные поля меняются; `null` очищает необязательное поле."""

    title: TitleStr | None = None
    description: TextStr | None = None
    priority: TaskPriority | None = None
    assignee_id: int | None = None
    department_id: int | None = Field(
        None,
        description="Сменить отдел: без нового `assignee_id` исполнитель — глава нового отдела.",
    )
    reviewer_id: int | None = None
    project_id: int | None = None
    labels: list[LabelStr] | None = Field(None, max_length=10)
    start_date: date | None = None
    due_date: date | None = None
    due_time: time | None = None

    @field_validator("labels")
    @classmethod
    def check_labels(cls, value: list[str] | None) -> list[str] | None:
        return unique_labels(value) if value is not None else None


class TaskProgressDTO(BaseModel):
    progress: Percent


class TaskMoveDTO(BaseModel):
    status: TaskStatus = Field(
        description=(
            "TODO / IN_PROGRESS / REVIEW (сдать на проверку). DONE — только через `accept`, "
            "возврат из REVIEW — через `return`."
        )
    )
    position: float = Field(description="Порядок в колонке: меньше — выше.")


class TaskSubmitDTO(BaseModel):
    result_note: TextStr | None = Field(None, description="Что сделано, где результат.")


class TaskAcceptDTO(BaseModel):
    score: Percent = Field(description="Оценка выполнения 0–100%.")
    comment: TextStr | None = None


class TaskReturnDTO(BaseModel):
    comment: RequiredTextStr = Field(description="Что доработать.")


class TaskRejectDTO(BaseModel):
    comment: RequiredTextStr = Field(description="Причина отказа — обязательна.")
    on_behalf_of_head: bool = Field(
        False,
        description=(
            "Отказ от имени руководителя («Rahbar nomidan»): проверяющий вносит решение "
            "руководителя. Руководителю самому не нужно."
        ),
    )


class TaskDelegateDTO(BaseModel):
    assignee_id: int = Field(description="Сотрудник отдела задачи, кому её передать.")


class TaskReviewDTO(BaseModel):
    outcome: ReviewOutcome = Field(
        description=(
            "GOOD — «Yaxshi bajarildi»: принять с оценкой `score` (за прошлые возвраты и "
            "«не выполнено» снимаются баллы). RETURNED — «Rahbar qaytardi»: вернуть на доработку. "
            "NOT_DONE — «Bajarilmadi»: вернуть исполнителю, считается провалом. "
            "Для RETURNED и NOT_DONE причина `comment` обязательна."
        )
    )
    score: Percent | None = Field(None, description="Оценка 0–100% — обязательна для GOOD.")
    comment: TextStr | None = Field(None, description="Комментарий; для возврата — причина.")
    on_behalf_of_head: bool = Field(
        False, description="Для RETURNED: вернуть от имени руководителя («Rahbar nomidan»)."
    )


class TaskCommentCreateDTO(BaseModel):
    text: RequiredTextStr


class ChecklistItemCreateDTO(BaseModel):
    text: ItemStr


class ChecklistItemUpdateDTO(BaseModel):
    text: ItemStr | None = None
    done: bool | None = None


class TaskFilterDTO(BaseModel):
    scope: TaskScope = Field(
        TaskScope.MINE,
        description=(
            "`mine` — где вы участник; `assigned` — вы исполнитель; `created` — вы поставили; "
            "`review` — ждут вашей оценки; `all` — все (нужно tasks.read)."
        ),
    )
    status: str | None = Field(
        None, description="Один или несколько статусов через запятую: `TODO,IN_PROGRESS`."
    )

    @field_validator("status")
    @classmethod
    def check_status(cls, value: str | None) -> str | None:
        if value:
            for part in value.split(","):
                TaskStatus(part.strip())
        return value or None

    @property
    def statuses(self) -> list[str]:
        return [p.strip() for p in self.status.split(",")] if self.status else []

    priority: TaskPriority | None = None
    assignee_id: int | None = None
    project_id: int | None = None
    department_id: int | None = Field(None, description="Отдел исполнителя в кадрах.")
    overdue: bool | None = Field(None, description="Только просроченные.")
    search: str | None = Field(None, max_length=100, description="По названию.")


class TaskBoardFilterDTO(BaseModel):
    scope: TaskScope = TaskScope.MINE
    assignee_id: int | None = None
    project_id: int | None = None
    department_id: int | None = None
    search: str | None = Field(None, max_length=100)


# ---------- задача: вывод ----------


class TaskCanDTO(BaseModel):
    """Что текущий пользователь может сделать с задачей — для кнопок интерфейса."""

    edit: bool = False
    delete: bool = False
    start: bool = False
    progress: bool = False
    submit: bool = False
    review: bool = False
    cancel: bool = False
    reopen: bool = False
    comment: bool = False
    attach: bool = False
    checklist: bool = False
    delegate: bool = Field(
        False, description="Глава отдела задачи может передать её сотруднику отдела."
    )
    reject: bool = Field(False, description="Отказать (вернуть с проверки), нужно tasks.reject.")
    reject_on_behalf: bool = Field(
        False, description="Можно отметить отказ «от имени руководителя»."
    )


class ChecklistItemDTO(BaseModel):
    id: int
    text: str
    done: bool
    position: int


class TaskAttachmentDTO(BaseModel):
    id: int
    file_name: str
    content_type: str
    file_size: int
    uploaded_by: ActorDTO | None = None
    created_at: datetime


class TaskListItemDTO(BaseModel):
    id: int
    title: str
    status: TaskStatus
    priority: TaskPriority
    creator: ActorDTO | None = None
    assignee: ActorDTO
    reviewer: ActorDTO | None = None
    project: TaskProjectShortDTO | None = None
    department: TaskDepartmentShortDTO | None = None
    labels: list[str]
    start_date: date | None = None
    due_date: date | None = None
    due_time: time | None = None
    overdue: bool
    progress: int
    position: float
    score: int | None = None
    on_time: bool | None = None
    rework_count: int
    fail_count: int = 0
    review_outcome: ReviewOutcome | None = None
    return_source: ReturnSource | None = Field(
        None, description="Кто вернул последним: HEAD — руководитель, CHECKER — проверяющий."
    )
    returned_on_behalf: bool = Field(False, description="Проверяющий вернул от имени руководителя.")
    checklist_total: int
    checklist_done: int
    attachments_count: int
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class TaskDTO(TaskListItemDTO):
    description: str | None = None
    checklist: list[ChecklistItemDTO]
    attachments: list[TaskAttachmentDTO]
    started_at: datetime | None = None
    submitted_at: datetime | None = None
    result_note: str | None = None
    review_comment: str | None = None
    reviewed_by: ActorDTO | None = None
    reviewed_at: datetime | None = None
    score_penalty: int | None = Field(None, description="Сколько баллов снято при приёмке.")
    next_penalty: int = Field(
        0, description="Сколько баллов снимется, если принять сейчас (по текущим настройкам)."
    )
    can: TaskCanDTO


class TaskCommentDTO(BaseModel):
    id: int
    author: ActorDTO | None = None
    text: str
    created_at: datetime


class TaskEventDTO(BaseModel):
    id: int
    actor: ActorDTO | None = None
    type: str
    data: dict
    created_at: datetime


class TaskBoardDTO(BaseModel):
    columns: dict[TaskStatus, list[TaskListItemDTO]] = Field(
        description=(
            "TODO, IN_PROGRESS, RETURNED, REVIEW, DONE (DONE — завершённые за последние дни)."
        )
    )


# ---------- ежедневный отчёт ----------


class DailyReportItemInDTO(BaseModel):
    task_id: int
    progress: Percent
    note: TextStr | None = None
    submit: bool = Field(False, description="Сдать задачу на проверку вместе с отчётом.")


class DailyReportSaveDTO(BaseModel):
    done_text: RequiredTextStr = Field(description="Что сделано за день.")
    plan_text: TextStr | None = Field(None, description="План на завтра.")
    blockers: TextStr | None = Field(None, description="Что мешает.")
    hours: Decimal | None = Field(None, ge=0, le=24, decimal_places=1)
    items: list[DailyReportItemInDTO] = Field(default_factory=list, max_length=50)

    @model_validator(mode="after")
    def unique_tasks(self) -> "DailyReportSaveDTO":
        ids = [item.task_id for item in self.items]
        if len(ids) != len(set(ids)):
            raise ValueError("Задача указана дважды")
        return self


class DailyReportReviewDTO(BaseModel):
    comment: TextStr | None = None
    rating: Percent | None = Field(None, description="Оценка дня 0–100 (нужно tasks.approve).")


class DailyReportItemDTO(BaseModel):
    id: int
    task_id: int | None = None
    task_title: str
    progress: int
    note: str | None = None
    submitted: bool


class DailyReportDTO(BaseModel):
    id: int
    user: ActorDTO
    report_date: date
    done_text: str
    plan_text: str | None = None
    blockers: str | None = None
    hours: Decimal | None = None
    items: list[DailyReportItemDTO]
    late: bool = Field(description="Написан после дня отчёта.")
    reviewer_comment: str | None = None
    rating: int | None = None
    rated_by: ActorDTO | None = None
    rated_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class MyDailyReportDTO(BaseModel):
    report_date: date
    workday: bool
    required: bool = Field(description="Вы обязаны писать отчёт (есть активная карточка в кадрах).")
    editable: bool
    report: DailyReportDTO | None = None
    open_tasks: list[TaskListItemDTO] = Field(description="Ваши открытые задачи для отчёта.")


class DailyReportDayDTO(BaseModel):
    report_date: date
    workday: bool
    report_id: int | None = None
    rating: int | None = None


class DailyReportFilterDTO(BaseModel):
    report_date: date | None = Field(None, description="День; без него — все дни.")
    user_id: int | None = None
    department_id: int | None = None


class MissingReportDTO(BaseModel):
    user: TaskPersonDTO


class MyReportsFilterDTO(BaseModel):
    date_from: date | None = Field(None, description="По умолчанию — 30 дней назад.")
    date_to: date | None = Field(None, description="По умолчанию — сегодня.")


# ---------- KPI ----------


class TaskDashboardFilterDTO(BaseModel):
    date_from: date | None = Field(None, description="По умолчанию — начало месяца.")
    date_to: date | None = Field(None, description="По умолчанию — сегодня.")
    department_id: int | None = None
    project_id: int | None = None
    user_id: int | None = Field(
        None, description="Только один человек. Свой KPI доступен без tasks.read."
    )

    @model_validator(mode="after")
    def check_period(self) -> "TaskDashboardFilterDTO":
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValueError("date_from позже date_to")
        return self


# ---------- уведомления ----------


class NotificationDTO(BaseModel):
    id: int
    type: str
    params: dict
    link: str | None = None
    read: bool
    created_at: datetime


class NotificationFilterDTO(BaseModel):
    unread: bool | None = Field(None, description="Только непрочитанные.")


class KpiPersonDTO(BaseModel):
    user: TaskPersonDTO
    done: int = Field(description="Принято задач за период.")
    avg_score: float | None = Field(None, description="Средняя оценка принятых задач, %.")
    on_time_rate: float | None = Field(None, description="Доля сданных в срок, %.")
    reports: int = Field(description="Отчётов за рабочие дни периода.")
    workdays: int = Field(description="Рабочих дней в периоде (0 — отчёт не обязателен).")
    report_rate: float | None = Field(None, description="Дисциплина отчётов, %.")
    open: int
    overdue: int
    in_review: int
    rework_avg: float | None = Field(None, description="Среднее число возвратов на доработку.")
    returned: int = Field(0, description="Сколько раз руководитель вернул задачи за период.")
    not_done: int = Field(0, description="Сколько раз задачи признаны невыполненными за период.")
    kpi: float | None = Field(None, description="Итоговый KPI 0–100.")


class KpiTotalsDTO(BaseModel):
    created: int
    done: int
    cancelled: int
    open: int
    overdue: int
    in_review: int
    returned: int = 0
    not_done: int = 0
    avg_score: float | None = None
    on_time_rate: float | None = None
    report_rate: float | None = None
    kpi: float | None = None


class KpiWeekDTO(BaseModel):
    week_start: date
    created: int
    done: int


class TaskDashboardDTO(BaseModel):
    date_from: date
    date_to: date
    weights: dict[str, float] = Field(description="Веса KPI: quality, on_time, reports.")
    totals: KpiTotalsDTO
    status_counts: dict[str, int] = Field(
        description="Открытые — сейчас; DONE и CANCELLED — завершённые за период."
    )
    trend: list[KpiWeekDTO]
    people: list[KpiPersonDTO] = Field(description="По убыванию KPI.")
    overdue: list[TaskListItemDTO] = Field(description="Просроченные открытые задачи (до 20).")
