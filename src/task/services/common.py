"""Общее для задач, отчётов и KPI: кто «сотрудник», люди из кадров, рабочие дни, уведомления."""

from collections.abc import Iterable
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import and_, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.account.models.user_model import UserORM, UserStatus
from src.account.schemas.user_schema import CurrentUserDTO
from src.application.mappers import actor
from src.common.responses.exceptions import StaffOnlyException
from src.hr.enums import EmployeeStatus
from src.hr.models.hr_model import HrDepartmentORM, HrEmployeeORM
from src.rbac.models.role_model import RoleORM
from src.rbac.permissions import RoleCode
from src.task import config
from src.task.enums import CLOSED_STATUSES, TASHKENT_TZ, NotificationType, TaskStatus
from src.task.models.task_model import NotificationORM, TaskORM
from src.task.schemas.task_schema import (
    ChecklistItemDTO,
    TaskAttachmentDTO,
    TaskDepartmentShortDTO,
    TaskListItemDTO,
    TaskPersonDTO,
    TaskProjectShortDTO,
)


def utcnow() -> datetime:
    return datetime.now(UTC)


def today() -> date:
    """«Сегодня» Фонда — по Ташкенту."""
    return datetime.now(TASHKENT_TZ).date()


def is_workday(day: date) -> bool:
    """Рабочий день по календарю настроек: неделя + перенесённые дни − праздники."""
    calendar = config.current().calendar
    if any(d.date == day for d in calendar.extra_workdays):
        return True
    if any(d.date == day for d in calendar.holidays):
        return False
    return day.weekday() in calendar.workdays


def workdays(start: date, end: date) -> list[date]:
    days: list[date] = []
    day = start
    while day <= end:
        if is_workday(day):
            days.append(day)
        day += timedelta(days=1)
    return days


def ensure_staff(user: CurrentUserDTO) -> None:
    """Задачи — для сотрудников платформы: заявитель и пользователь без роли не допускаются."""
    if user.is_superuser:
        return
    if user.role is None or user.role.code == RoleCode.APPLICANT:
        raise StaffOnlyException()


def staff_users_stmt():
    """Активные пользователи-сотрудники: есть роль и она не «заявитель»."""
    return (
        select(UserORM)
        .join(RoleORM, RoleORM.id == UserORM.role_id)
        .where(UserORM.status == UserStatus.ACTIVE, RoleORM.code != RoleCode.APPLICANT)
    )


async def is_staff_user(session: AsyncSession, user_id: int) -> bool:
    found = await session.scalar(
        staff_users_stmt().where(UserORM.id == user_id).with_only_columns(UserORM.id)
    )
    return found is not None


async def hr_cards(session: AsyncSession, user_ids: Iterable[int]) -> dict[int, HrEmployeeORM]:
    ids = list(set(user_ids))
    if not ids:
        return {}
    rows = await session.scalars(select(HrEmployeeORM).where(HrEmployeeORM.user_id.in_(ids)))
    return {row.user_id: row for row in rows if row.user_id is not None}


def person(user: UserORM, card: HrEmployeeORM | None) -> TaskPersonDTO:
    return TaskPersonDTO(
        id=user.id,
        full_name=user.full_name or (card.full_name if card else None),
        username=user.username,
        position=card.position.name if card and card.position else None,
        department=card.department.name if card and card.department else None,
        department_id=card.department_id if card else None,
    )


async def department_user_ids(session: AsyncSession, department_id: int) -> list[int]:
    rows = await session.scalars(
        select(HrEmployeeORM.user_id).where(
            HrEmployeeORM.department_id == department_id, HrEmployeeORM.user_id.is_not(None)
        )
    )
    return [row for row in rows if row is not None]


async def department_tree_ids(session: AsyncSession, department_id: int) -> set[int]:
    """Отдел и все его подотделы."""
    found = {department_id}
    frontier = {department_id}
    while frontier:
        rows = await session.scalars(
            select(HrDepartmentORM.id).where(
                HrDepartmentORM.parent_id.in_(frontier), HrDepartmentORM.id.not_in(found)
            )
        )
        frontier = set(rows)
        found |= frontier
    return found


async def department_head_user_id(session: AsyncSession, department_id: int) -> int | None:
    """Учётка главы отдела по кадрам (глава назначен и привязан к пользователю)."""
    return await session.scalar(
        select(HrEmployeeORM.user_id)
        .join(HrDepartmentORM, HrDepartmentORM.head_employee_id == HrEmployeeORM.id)
        .where(HrDepartmentORM.id == department_id)
    )


async def headed_department_ids(session: AsyncSession, user_id: int) -> set[int]:
    """Отделы, которыми руководит пользователь, вместе с их подотделами."""
    rows = await session.scalars(
        select(HrDepartmentORM.id)
        .join(HrEmployeeORM, HrEmployeeORM.id == HrDepartmentORM.head_employee_id)
        .where(HrEmployeeORM.user_id == user_id)
    )
    result: set[int] = set()
    for department_id in rows:
        result |= await department_tree_ids(session, department_id)
    return result


async def department_member_ids(session: AsyncSession, department_id: int) -> set[int]:
    """Активные сотрудники отдела и его подотделов (по карточкам в кадрах) и глава отдела."""
    tree = await department_tree_ids(session, department_id)
    rows = await session.scalars(
        staff_users_stmt()
        .join(HrEmployeeORM, HrEmployeeORM.user_id == UserORM.id)
        .where(HrEmployeeORM.department_id.in_(tree))
        .with_only_columns(UserORM.id)
    )
    members = set(rows)
    head = await department_head_user_id(session, department_id)
    if head is not None:
        members.add(head)
    return members


async def reporting_user_ids(session: AsyncSession) -> set[int]:
    """Кто обязан писать ежедневный отчёт: активная карточка в кадрах и активная учётка,
    кроме освобождённых; отчёт выключен в настройках — никто."""
    reports = config.current().reports
    if not reports.required:
        return set()
    rows = await session.scalars(
        select(HrEmployeeORM.user_id)
        .join(UserORM, UserORM.id == HrEmployeeORM.user_id)
        .where(
            HrEmployeeORM.status == EmployeeStatus.ACTIVE,
            UserORM.status == UserStatus.ACTIVE,
        )
    )
    return {row for row in rows if row is not None} - set(reports.exempt_user_ids)


async def manager_of(session: AsyncSession, user_id: int) -> int | None:
    """Руководитель по структуре кадров: глава отдела сотрудника, а если это он сам —
    глава вышестоящего отдела."""
    card = await session.scalar(select(HrEmployeeORM).where(HrEmployeeORM.user_id == user_id))
    department_id = card.department_id if card else None
    seen: set[int] = set()
    while department_id and department_id not in seen:
        seen.add(department_id)
        department = await session.get(HrDepartmentORM, department_id)
        if department is None:
            return None
        if department.head_employee_id:
            head = await session.get(HrEmployeeORM, department.head_employee_id)
            if head and head.user_id and head.user_id != user_id:
                return head.user_id
        department_id = department.parent_id
    return None


END_OF_DAY = time(23, 59, 59)


def due_moment(due_date: date | None, due_time: time | None) -> datetime | None:
    """Срок как момент по Ташкенту: дата и время, без времени — конец дня."""
    if due_date is None:
        return None
    return datetime.combine(due_date, due_time or END_OF_DAY, tzinfo=TASHKENT_TZ)


def is_overdue(task: TaskORM, on: date | None = None) -> bool:
    """Срок прошёл, а задача не закрыта. `on` — «на конец этого дня» (для прошлых дат)."""
    if task.due_date is None or task.status in CLOSED_STATUSES:
        return False
    if on is not None and on != today():
        return task.due_date < on
    return due_moment(task.due_date, task.due_time) < datetime.now(TASHKENT_TZ)


def overdue_clause():
    """SQL: срок прошёл (дата раньше сегодня или сегодня, но время уже прошло)."""
    now = datetime.now(TASHKENT_TZ)
    return or_(
        TaskORM.due_date < now.date(),
        and_(
            TaskORM.due_date == now.date(),
            TaskORM.due_time.is_not(None),
            TaskORM.due_time < now.time().replace(tzinfo=None),
        ),
    )


def task_item(task: TaskORM) -> TaskListItemDTO:
    return TaskListItemDTO(
        id=task.id,
        title=task.title,
        status=TaskStatus(task.status),
        priority=task.priority,
        creator=actor(task.creator),
        assignee=actor(task.assignee),
        reviewer=actor(task.reviewer),
        project=TaskProjectShortDTO(
            id=task.project.id, name=task.project.name, color=task.project.color
        )
        if task.project
        else None,
        department=TaskDepartmentShortDTO(id=task.department.id, name=task.department.name)
        if task.department
        else None,
        labels=task.labels or [],
        start_date=task.start_date,
        due_date=task.due_date,
        due_time=task.due_time,
        overdue=is_overdue(task),
        progress=task.progress,
        position=task.position,
        score=task.score,
        on_time=task.on_time,
        rework_count=task.rework_count,
        fail_count=task.fail_count or 0,
        review_outcome=task.review_outcome,
        return_source=task.return_source,
        returned_on_behalf=bool(task.returned_on_behalf),
        checklist_total=len(task.checklist),
        checklist_done=sum(1 for item in task.checklist if item.done),
        attachments_count=len(task.attachments),
        completed_at=task.completed_at,
        created_at=task.created_at,
        updated_at=task.updated_at,
    )


def checklist_dtos(task: TaskORM) -> list[ChecklistItemDTO]:
    return [
        ChecklistItemDTO(id=i.id, text=i.text, done=i.done, position=i.position)
        for i in task.checklist
    ]


def attachment_dtos(task: TaskORM) -> list[TaskAttachmentDTO]:
    return [
        TaskAttachmentDTO(
            id=a.id,
            file_name=a.file_name,
            content_type=a.content_type,
            file_size=a.file_size,
            uploaded_by=actor(a.uploaded_by),
            created_at=a.created_at,
        )
        for a in task.attachments
    ]


def task_link(task_id: int) -> str:
    return f"/tasks?task={task_id}"


def notify(
    session: AsyncSession,
    user_ids: Iterable[int | None],
    type_: NotificationType,
    params: dict,
    link: str | None,
    exclude: int | None = None,
) -> None:
    """Уведомления в той же транзакции; себе — не шлём; выключенный тип — не шлём."""
    if type_ in config.current().disabled_notifications:
        return
    for user_id in {u for u in user_ids if u and u != exclude}:
        session.add(NotificationORM(user_id=user_id, type=type_, params=params, link=link))


async def notify_once(
    session: AsyncSession,
    user_id: int,
    type_: NotificationType,
    params: dict,
    link: str | None,
    dedup_key: str,
) -> bool:
    """Напоминание планировщика: одно и то же один раз, даже из нескольких процессов."""
    if type_ in config.current().disabled_notifications:
        return False
    result = await session.execute(
        insert(NotificationORM)
        .values(user_id=user_id, type=type_, params=params, link=link, dedup_key=dedup_key)
        .on_conflict_do_nothing(index_elements=["dedup_key"])
        .returning(NotificationORM.id)
    )
    return result.scalar_one_or_none() is not None
