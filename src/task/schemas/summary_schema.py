"""Список возвратов/отказов и кунлик (ежедневная) сводка для проверяющего — на печать."""

from datetime import date, datetime, time
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from src.application.schemas.application_schema import ActorDTO
from src.task.enums import TaskStatus
from src.task.schemas.task_schema import (
    DailyReportDTO,
    TaskDepartmentShortDTO,
    TaskPersonDTO,
)

ReturnKind = Literal["HEAD", "CHECKER", "NOT_DONE"]


class TaskBriefDTO(BaseModel):
    id: int
    title: str
    status: TaskStatus
    assignee: ActorDTO | None = None
    department: TaskDepartmentShortDTO | None = None
    due_date: date | None = None
    due_time: time | None = None


# ---------- возвраты и отказы ----------


class TaskReturnsFilterDTO(BaseModel):
    date_from: date | None = Field(None, description="С какого дня (по Ташкенту).")
    date_to: date | None = Field(None, description="По какой день включительно.")
    kind: ReturnKind | None = Field(
        None,
        description=(
            "HEAD — «Rahbar qaytardi» (руководитель или от его имени), CHECKER — вернул "
            "проверяющий от своего имени, NOT_DONE — «Bajarilmadi»."
        ),
    )
    assignee_id: int | None = None
    department_id: int | None = None
    search: str | None = Field(None, max_length=100, description="Название задачи.")

    @model_validator(mode="after")
    def check_period(self) -> "TaskReturnsFilterDTO":
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValueError("date_from позже date_to")
        return self


class TaskReturnRowDTO(BaseModel):
    id: int = Field(description="ID записи журнала.")
    kind: ReturnKind
    rejected: bool = Field(description="Через «Rad etish» (а не итог проверки).")
    on_behalf: bool = Field(description="Проверяющий вернул от имени руководителя.")
    comment: str | None = None
    actor: ActorDTO | None = None
    created_at: datetime
    task: TaskBriefDTO


# ---------- ежедневная сводка ----------


class SummaryTaskDTO(TaskBriefDTO):
    score: int | None = None
    on_time: bool | None = None
    comment: str | None = Field(None, description="Причина возврата / комментарий к оценке.")
    kind: ReturnKind | None = None
    on_behalf: bool = False
    actor: ActorDTO | None = Field(None, description="Кто поставил / принял / вернул.")
    at: datetime | None = None


class SummaryPersonDTO(BaseModel):
    user: TaskPersonDTO
    report_required: bool
    report: DailyReportDTO | None = None
    assigned: list[SummaryTaskDTO] = Field(description="Новые задачи за день.")
    submitted: list[SummaryTaskDTO] = Field(description="Сданы на проверку за день.")
    done: list[SummaryTaskDTO] = Field(description="Приняты за день, с оценкой.")
    returned: list[SummaryTaskDTO] = Field(description="Возвращены/отказ за день, с причиной.")
    overdue: list[SummaryTaskDTO] = Field(description="Просрочены на конец дня.")
    open: int = Field(description="Открытых задач сейчас.")


class SummaryDepartmentDTO(BaseModel):
    department: TaskDepartmentShortDTO | None = None
    people: list[SummaryPersonDTO]


class SummaryTotalsDTO(BaseModel):
    assigned: int = 0
    submitted: int = 0
    done: int = 0
    returned: int = Field(0, description="Возвраты и отказы (без «Bajarilmadi»).")
    returned_by_head: int = Field(0, description="Из них «Rahbar qaytardi».")
    not_done: int = 0
    overdue: int = 0
    reports_written: int = 0
    reports_missing: int = 0
    people: int = 0


class DailySummaryFilterDTO(BaseModel):
    report_date: date | None = Field(None, description="День; по умолчанию — сегодня.")
    department_id: int | None = Field(None, description="Только отдел (с подотделами).")


class DailySummaryDTO(BaseModel):
    report_date: date
    workday: bool
    generated_at: datetime
    generated_by: ActorDTO | None = None
    totals: SummaryTotalsDTO
    departments: list[SummaryDepartmentDTO]
