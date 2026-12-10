"""Список возвратов и отказов («Rad etilganlar») и ежедневная сводка для проверяющего."""

from collections import defaultdict
from datetime import date, datetime, time, timedelta

from sqlalchemy import Select, and_, func, or_, select

from src.account.models.user_model import UserORM, UserStatus
from src.account.schemas.user_schema import CurrentUserDTO
from src.application.mappers import actor
from src.common.responses.exceptions import PermissionDeniedException
from src.hr.enums import EmployeeStatus
from src.hr.models.hr_model import HrDepartmentORM, HrEmployeeORM
from src.task.enums import (
    CLOSED_STATUSES,
    OPEN_STATUSES,
    TASHKENT_TZ,
    ReturnSource,
    TaskEventType,
    TaskStatus,
)
from src.task.models.task_model import DailyReportORM, TaskEventORM, TaskORM
from src.task.schemas.summary_schema import (
    DailySummaryDTO,
    DailySummaryFilterDTO,
    SummaryDepartmentDTO,
    SummaryPersonDTO,
    SummaryTaskDTO,
    SummaryTotalsDTO,
    TaskBriefDTO,
    TaskReturnRowDTO,
    TaskReturnsFilterDTO,
)
from src.task.schemas.task_schema import TaskDepartmentShortDTO
from src.task.services.common import (
    department_tree_ids,
    due_moment,
    ensure_staff,
    headed_department_ids,
    is_workday,
    person,
    reporting_user_ids,
    today,
    utcnow,
)
from src.task.services.report_service import report_dto
from src.utils.base_service import BaseService

RETURN_EVENTS = (TaskEventType.RETURNED, TaskEventType.REJECTED, TaskEventType.NOT_DONE)


def day_bounds(day: date) -> tuple[datetime, datetime]:
    start = datetime.combine(day, time.min, TASHKENT_TZ)
    return start, start + timedelta(days=1)


def return_kind(event: TaskEventORM) -> str:
    if event.type == TaskEventType.NOT_DONE:
        return "NOT_DONE"
    return "HEAD" if (event.data or {}).get("source") == ReturnSource.HEAD else "CHECKER"


def brief(task: TaskORM) -> TaskBriefDTO:
    return TaskBriefDTO(
        id=task.id,
        title=task.title,
        status=TaskStatus(task.status),
        assignee=actor(task.assignee),
        department=TaskDepartmentShortDTO(id=task.department.id, name=task.department.name)
        if task.department
        else None,
        due_date=task.due_date,
        due_time=task.due_time,
    )


class TaskSummaryService(BaseService):
    # ---------- возвраты и отказы ----------

    async def _visible(self, stmt: Select, user: CurrentUserDTO) -> Select:
        """tasks.read — все; иначе задачи, где вы участник, задачи отделов, которыми вы
        руководите, и возвраты, которые сделали вы."""
        if user.has_permission("tasks.read"):
            return stmt
        uid = user.id
        headed = await headed_department_ids(self.db.session, uid)
        return stmt.where(
            or_(
                TaskORM.creator_id == uid,
                TaskORM.assignee_id == uid,
                TaskORM.reviewer_id == uid,
                TaskORM.department_id.in_(headed or {0}),
                TaskEventORM.actor_id == uid,
            )
        )

    async def returns(
        self,
        user: CurrentUserDTO,
        filters: TaskReturnsFilterDTO,
        page: int | None,
        per_page: int | None,
    ) -> dict:
        ensure_staff(user)
        stmt = (
            select(TaskEventORM, TaskORM)
            .join(TaskORM, TaskORM.id == TaskEventORM.task_id)
            .where(TaskEventORM.type.in_([e.value for e in RETURN_EVENTS]))
        )
        stmt = await self._visible(stmt, user)
        if filters.date_from:
            stmt = stmt.where(TaskEventORM.created_at >= day_bounds(filters.date_from)[0])
        if filters.date_to:
            stmt = stmt.where(TaskEventORM.created_at < day_bounds(filters.date_to)[1])
        source = TaskEventORM.data["source"].astext
        match filters.kind:
            case "NOT_DONE":
                stmt = stmt.where(TaskEventORM.type == TaskEventType.NOT_DONE)
            case "HEAD":
                stmt = stmt.where(source == ReturnSource.HEAD)
            case "CHECKER":
                stmt = stmt.where(
                    TaskEventORM.type != TaskEventType.NOT_DONE,
                    or_(source.is_(None), source != ReturnSource.HEAD),
                )
        if filters.assignee_id is not None:
            stmt = stmt.where(TaskORM.assignee_id == filters.assignee_id)
        if filters.department_id is not None:
            tree = await department_tree_ids(self.db.session, filters.department_id)
            members = select(HrEmployeeORM.user_id).where(HrEmployeeORM.department_id.in_(tree))
            stmt = stmt.where(
                or_(TaskORM.department_id.in_(tree), TaskORM.assignee_id.in_(members))
            )
        if filters.search:
            stmt = stmt.where(TaskORM.title.ilike(f"%{filters.search.strip()}%"))

        total = (
            await self.db.session.scalar(
                select(func.count()).select_from(stmt.order_by(None).subquery())
            )
            or 0
        )
        stmt = stmt.order_by(TaskEventORM.created_at.desc(), TaskEventORM.id.desc())
        if page and per_page:
            stmt = stmt.offset((page - 1) * per_page).limit(per_page)
        items = []
        for event, task in (await self.db.session.execute(stmt)).unique():
            data = event.data or {}
            items.append(
                TaskReturnRowDTO(
                    id=event.id,
                    kind=return_kind(event),
                    rejected=event.type == TaskEventType.REJECTED,
                    on_behalf=bool(data.get("on_behalf")),
                    comment=data.get("comment"),
                    actor=actor(event.actor),
                    created_at=event.created_at,
                    task=brief(task),
                )
            )
        return {
            "items": items,
            "pagination": {
                "page": page or 1,
                "per_page": per_page or total,
                "total": total,
                "pages": -(-total // per_page) if per_page else 1,
            },
        }

    # ---------- ежедневная сводка ----------

    async def daily_summary(
        self, user: CurrentUserDTO, filters: DailySummaryFilterDTO
    ) -> DailySummaryDTO:
        ensure_staff(user)
        if not (user.has_permission("tasks.read") or user.has_permission("tasks.approve")):
            raise PermissionDeniedException()
        session = self.db.session
        day = filters.report_date or today()
        start_at, end_at = day_bounds(day)
        current = today()

        # Сотрудники: активная учётка и активная карточка в кадрах (как в списке людей).
        staff_stmt = (
            select(UserORM, HrEmployeeORM)
            .join(HrEmployeeORM, HrEmployeeORM.user_id == UserORM.id)
            .where(
                UserORM.status == UserStatus.ACTIVE,
                HrEmployeeORM.status == EmployeeStatus.ACTIVE,
            )
        )
        tree: set[int] | None = None
        if filters.department_id is not None:
            tree = await department_tree_ids(session, filters.department_id)
            staff_stmt = staff_stmt.where(HrEmployeeORM.department_id.in_(tree))
        staff: dict[int, tuple[UserORM, HrEmployeeORM]] = {}
        for row_user, card in await session.execute(staff_stmt):
            staff.setdefault(row_user.id, (row_user, card))

        # События дня по задачам: поставлены, сданы, приняты, возвращены.
        events = list(
            (
                await session.execute(
                    select(TaskEventORM, TaskORM)
                    .join(TaskORM, TaskORM.id == TaskEventORM.task_id)
                    .where(
                        TaskEventORM.created_at >= start_at,
                        TaskEventORM.created_at < end_at,
                        TaskEventORM.type.in_(
                            [
                                TaskEventType.CREATED,
                                TaskEventType.SUBMITTED,
                                TaskEventType.ACCEPTED,
                                *RETURN_EVENTS,
                            ]
                        ),
                    )
                    .order_by(TaskEventORM.created_at, TaskEventORM.id)
                )
            ).unique()
        )

        # Просрочены на конец дня: срок прошёл, а задача не была закрыта к этому моменту.
        moment = min(end_at, datetime.now(TASHKENT_TZ)) if day >= current else end_at
        overdue_tasks = list(
            (
                await session.scalars(
                    select(TaskORM).where(
                        TaskORM.due_date.is_not(None),
                        TaskORM.due_date <= day,
                        TaskORM.created_at < end_at,
                        or_(
                            TaskORM.status.in_([s.value for s in OPEN_STATUSES]),
                            and_(
                                TaskORM.status.in_([s.value for s in CLOSED_STATUSES]),
                                TaskORM.completed_at >= end_at,
                            ),
                        ),
                    )
                )
            ).unique()
        )
        overdue_tasks = [t for t in overdue_tasks if due_moment(t.due_date, t.due_time) < moment]
        open_counts: dict[int, int] = defaultdict(int)
        for assignee_id, count in await session.execute(
            select(TaskORM.assignee_id, func.count())
            .where(TaskORM.status.in_([s.value for s in OPEN_STATUSES]))
            .group_by(TaskORM.assignee_id)
        ):
            open_counts[assignee_id] = count

        workday = is_workday(day)
        required = await reporting_user_ids(session) if workday else set()
        reports = {
            r.user_id: r
            for r in await session.scalars(
                select(DailyReportORM).where(DailyReportORM.report_date == day)
            )
        }

        buckets: dict[int, dict[str, list[SummaryTaskDTO]]] = defaultdict(lambda: defaultdict(list))
        for event, task in events:
            data = event.data or {}
            item = SummaryTaskDTO(
                **brief(task).model_dump(),
                actor=actor(event.actor),
                at=event.created_at,
            )
            match event.type:
                case TaskEventType.CREATED:
                    key = "assigned"
                case TaskEventType.SUBMITTED:
                    key = "submitted"
                    item.comment = data.get("note")
                case TaskEventType.ACCEPTED:
                    key = "done"
                    item.score = data.get("score")
                    item.on_time = task.on_time
                    item.comment = data.get("comment")
                case _:
                    key = "returned"
                    item.kind = return_kind(event)
                    item.on_behalf = bool(data.get("on_behalf"))
                    item.comment = data.get("comment")
            buckets[task.assignee_id][key].append(item)
        for task in overdue_tasks:
            buckets[task.assignee_id]["overdue"].append(SummaryTaskDTO(**brief(task).model_dump()))

        # В сводке — все сотрудники из кадров; задачи людей без карточки не теряются.
        extra_ids = set(buckets) - set(staff)
        if tree is None and extra_ids:
            for row_user in await session.scalars(select(UserORM).where(UserORM.id.in_(extra_ids))):
                staff[row_user.id] = (row_user, None)

        departments: dict[int | None, list[SummaryPersonDTO]] = defaultdict(list)
        names: dict[int, str] = {}
        if any(card and card.department_id for _, card in staff.values()):
            ids = {card.department_id for _, card in staff.values() if card and card.department_id}
            names = {
                d.id: d.name
                for d in await session.scalars(
                    select(HrDepartmentORM).where(HrDepartmentORM.id.in_(ids))
                )
            }
        totals = defaultdict(int)
        for user_id, (row_user, card) in staff.items():
            mine = buckets.get(user_id, {})
            report = reports.get(user_id)
            is_required = user_id in required
            entry = SummaryPersonDTO(
                user=person(row_user, card),
                report_required=is_required,
                report=report_dto(report) if report else None,
                assigned=mine.get("assigned", []),
                submitted=mine.get("submitted", []),
                done=mine.get("done", []),
                returned=mine.get("returned", []),
                overdue=mine.get("overdue", []),
                open=open_counts.get(user_id, 0),
            )
            departments[card.department_id if card else None].append(entry)
            totals["assigned"] += len(entry.assigned)
            totals["submitted"] += len(entry.submitted)
            totals["done"] += len(entry.done)
            totals["returned"] += sum(1 for t in entry.returned if t.kind != "NOT_DONE")
            totals["returned_by_head"] += sum(1 for t in entry.returned if t.kind == "HEAD")
            totals["not_done"] += sum(1 for t in entry.returned if t.kind == "NOT_DONE")
            totals["overdue"] += len(entry.overdue)
            totals["reports_written"] += report is not None
            totals["reports_missing"] += is_required and report is None

        result = []
        for department_id, people in departments.items():
            people.sort(key=lambda p: (p.user.full_name or p.user.username).lower())
            result.append(
                SummaryDepartmentDTO(
                    department=TaskDepartmentShortDTO(
                        id=department_id, name=names.get(department_id, "")
                    )
                    if department_id
                    else None,
                    people=people,
                )
            )
        result.sort(
            key=lambda d: (d.department is None, (d.department.name if d.department else ""))
        )
        return DailySummaryDTO(
            report_date=day,
            workday=workday,
            generated_at=utcnow(),
            generated_by=actor(await session.get(UserORM, user.id)),
            totals=SummaryTotalsDTO(people=len(staff), **totals),
            departments=result,
        )
