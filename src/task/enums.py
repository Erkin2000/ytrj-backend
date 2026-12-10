"""Задачи: статусы, приоритеты, события, уведомления. Настраиваемое — в src/task/config.py."""

from datetime import timedelta, timezone
from enum import StrEnum

TASHKENT_TZ = timezone(timedelta(hours=5), name="Asia/Tashkent")


class TaskStatus(StrEnum):
    TODO = "TODO"
    IN_PROGRESS = "IN_PROGRESS"
    REVIEW = "REVIEW"
    DONE = "DONE"
    CANCELLED = "CANCELLED"


OPEN_STATUSES = (TaskStatus.TODO, TaskStatus.IN_PROGRESS, TaskStatus.REVIEW)
CLOSED_STATUSES = (TaskStatus.DONE, TaskStatus.CANCELLED)


class TaskPriority(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    URGENT = "URGENT"


class TaskScope(StrEnum):
    """Какие задачи в списке: свои (любое участие), назначенные мне, созданные мной,
    на мою проверку, задачи отделов, которыми я руковожу, все (нужно tasks.read)."""

    MINE = "mine"
    ASSIGNED = "assigned"
    CREATED = "created"
    REVIEW = "review"
    DEPARTMENT = "department"
    ALL = "all"


class ReviewOutcome(StrEnum):
    """Итог проверки: хорошо выполнено (принято с оценкой), руководитель вернул на доработку,
    не выполнено (тоже возврат, но считается провалом для KPI)."""

    GOOD = "GOOD"
    RETURNED = "RETURNED"
    NOT_DONE = "NOT_DONE"


class TaskEventType(StrEnum):
    CREATED = "CREATED"
    UPDATED = "UPDATED"
    ASSIGNED = "ASSIGNED"
    STARTED = "STARTED"
    PROGRESS = "PROGRESS"
    SUBMITTED = "SUBMITTED"
    RETURNED = "RETURNED"
    NOT_DONE = "NOT_DONE"
    ACCEPTED = "ACCEPTED"
    CANCELLED = "CANCELLED"
    REOPENED = "REOPENED"
    COMMENTED = "COMMENTED"
    FILE_ADDED = "FILE_ADDED"
    FILE_DELETED = "FILE_DELETED"


class NotificationType(StrEnum):
    TASK_ASSIGNED = "TASK_ASSIGNED"
    TASK_SUBMITTED = "TASK_SUBMITTED"
    TASK_ACCEPTED = "TASK_ACCEPTED"
    TASK_RETURNED = "TASK_RETURNED"
    TASK_NOT_DONE = "TASK_NOT_DONE"
    TASK_COMMENTED = "TASK_COMMENTED"
    TASK_DUE_SOON = "TASK_DUE_SOON"
    TASK_OVERDUE = "TASK_OVERDUE"
    REPORT_MISSING = "REPORT_MISSING"
    REPORT_REVIEWED = "REPORT_REVIEWED"
