"""KPI по задачам и отчётам за период.

На человека: качество (средняя оценка принятых задач), в срок (доля сданных не позже срока),
дисциплина отчётов (отчёты ÷ рабочие дни, если отчёт обязателен).
KPI = взвешенное среднее имеющихся частей (веса — в настройках задач); нет ни одной части — нет KPI.
"""

from collections import defaultdict
from datetime import date, datetime, time, timedelta

from sqlalchemy import func, or_, select

from src.account.models.user_model import UserORM
from src.account.schemas.user_schema import CurrentUserDTO
from src.common.responses.exceptions import PermissionDeniedException
from src.task import config
from src.task.enums import OPEN_STATUSES, TASHKENT_TZ, TaskEventType, TaskStatus
from src.task.models.task_model import DailyReportORM, TaskEventORM, TaskORM
from src.task.schemas.task_schema import (
    KpiPersonDTO,
    KpiTotalsDTO,
    KpiWeekDTO,
    TaskDashboardDTO,
    TaskDashboardFilterDTO,
)
from src.task.services.common import (
    department_user_ids,
    ensure_staff,
    hr_cards,
    is_overdue,
    person,
    reporting_user_ids,
    task_item,
    today,
    workdays,
)
from src.utils.base_service import BaseService


def local_day(moment: datetime) -> date:
    return moment.astimezone(TASHKENT_TZ).date()


def mean(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 1) if values else None


def percent(part: int, whole: int) -> float | None:
    return round(100 * part / whole, 1) if whole else None


def kpi_score(quality: float | None, on_time: float | None, reports: float | None) -> float | None:
    parts = {"quality": quality, "on_time": on_time, "reports": reports}
    weights = config.current().kpi.weights()
    weighted = [(weights[k], v) for k, v in parts.items() if v is not None]
    total = sum(w for w, _ in weighted)
    return round(sum(w * v for w, v in weighted) / total, 1) if total else None


class TaskKpiService(BaseService):
    async def dashboard(
        self, user: CurrentUserDTO, filters: TaskDashboardFilterDTO
    ) -> TaskDashboardDTO:
        ensure_staff(user)
        own_only = filters.user_id is not None and filters.user_id == user.id
        if not own_only and not user.has_permission("tasks.read"):
            raise PermissionDeniedException()

        current = today()
        end = filters.date_to or current
        start = filters.date_from or end.replace(day=1)
        start_at = datetime.combine(start, time.min, TASHKENT_TZ)
        end_at = datetime.combine(end + timedelta(days=1), time.min, TASHKENT_TZ)

        scope_ids: set[int] | None = None
        if filters.user_id is not None:
            scope_ids = {filters.user_id}
        if filters.department_id is not None:
            department = set(await department_user_ids(self.db.session, filters.department_id))
            scope_ids = department if scope_ids is None else scope_ids & department

        stmt = select(TaskORM).where(
            or_(
                TaskORM.status.in_([s.value for s in OPEN_STATUSES]),
                TaskORM.created_at.between(start_at, end_at),
                TaskORM.completed_at.between(start_at, end_at),
            )
        )
        if scope_ids is not None:
            stmt = stmt.where(TaskORM.assignee_id.in_(scope_ids or {0}))
        if filters.project_id is not None:
            stmt = stmt.where(TaskORM.project_id == filters.project_id)
        tasks = list((await self.db.session.scalars(stmt)).unique())

        def in_period(moment: datetime | None) -> bool:
            return moment is not None and start_at <= moment < end_at

        created = [t for t in tasks if in_period(t.created_at)]
        done = [t for t in tasks if t.status == TaskStatus.DONE and in_period(t.completed_at)]
        cancelled = [
            t for t in tasks if t.status == TaskStatus.CANCELLED and in_period(t.completed_at)
        ]
        open_now = [t for t in tasks if t.status in OPEN_STATUSES]
        overdue = [t for t in open_now if is_overdue(t, current)]

        # Отчёты: только по рабочим дням периода, не позже сегодня, у тех, кто обязан.
        report_days = workdays(start, min(end, current))
        required = await reporting_user_ids(self.db.session)
        if scope_ids is not None:
            required &= scope_ids
        reports_by_user: dict[int, int] = defaultdict(int)
        if report_days and required:
            rows = await self.db.session.scalars(
                select(DailyReportORM.user_id).where(
                    DailyReportORM.user_id.in_(required),
                    DailyReportORM.report_date.in_(report_days),
                )
            )
            for user_id in rows:
                reports_by_user[user_id] += 1

        # Итоги проверки за период: «Rahbar qaytardi» и «Bajarilmadi» по исполнителям.
        outcome_stmt = (
            select(TaskORM.assignee_id, TaskEventORM.type, func.count())
            .join(TaskORM, TaskORM.id == TaskEventORM.task_id)
            .where(
                TaskEventORM.type.in_(
                    [TaskEventType.RETURNED, TaskEventType.REJECTED, TaskEventType.NOT_DONE]
                ),
                TaskEventORM.created_at >= start_at,
                TaskEventORM.created_at < end_at,
            )
            .group_by(TaskORM.assignee_id, TaskEventORM.type)
        )
        if scope_ids is not None:
            outcome_stmt = outcome_stmt.where(TaskORM.assignee_id.in_(scope_ids or {0}))
        if filters.project_id is not None:
            outcome_stmt = outcome_stmt.where(TaskORM.project_id == filters.project_id)
        returned_by: dict[int, int] = defaultdict(int)
        not_done_by: dict[int, int] = defaultdict(int)
        for assignee_id, event_type, count in await self.db.session.execute(outcome_stmt):
            target = not_done_by if event_type == TaskEventType.NOT_DONE else returned_by
            target[assignee_id] += count

        # Люди: исполнители задач в выборке и обязанные отчитываться.
        reviewed_ids = set(returned_by) | set(not_done_by)
        people_ids = {t.assignee_id for t in tasks} | required | reviewed_ids
        if filters.project_id is not None:
            people_ids = {t.assignee_id for t in tasks} | reviewed_ids
        if scope_ids is not None:
            people_ids &= scope_ids
        users = {
            u.id: u
            for u in await self.db.session.scalars(
                select(UserORM).where(UserORM.id.in_(people_ids or {0}))
            )
        }
        cards = await hr_cards(self.db.session, users)

        people: list[KpiPersonDTO] = []
        for user_id, row in users.items():
            mine_done = [t for t in done if t.assignee_id == user_id]
            mine_open = [t for t in open_now if t.assignee_id == user_id]
            quality = mean([t.score for t in mine_done if t.score is not None])
            on_time = percent(sum(1 for t in mine_done if t.on_time), len(mine_done))
            # Workdays count from the day the account appeared: a newcomer is not "missing" earlier days
            joined = local_day(row.created_at)
            days = sum(1 for d in report_days if d >= joined) if user_id in required else 0
            reports = reports_by_user.get(user_id, 0)
            report_rate = percent(reports, days)
            people.append(
                KpiPersonDTO(
                    user=person(row, cards.get(user_id)),
                    done=len(mine_done),
                    avg_score=quality,
                    on_time_rate=on_time,
                    reports=reports,
                    workdays=days,
                    report_rate=report_rate,
                    open=len(mine_open),
                    overdue=sum(1 for t in mine_open if is_overdue(t, current)),
                    in_review=sum(1 for t in mine_open if t.status == TaskStatus.REVIEW),
                    rework_avg=mean([t.rework_count for t in mine_done]),
                    returned=returned_by.get(user_id, 0),
                    not_done=not_done_by.get(user_id, 0),
                    kpi=kpi_score(quality, on_time, report_rate),
                )
            )
        people.sort(key=lambda p: (p.kpi is None, -(p.kpi or 0), p.user.full_name or ""))

        total_workdays = sum(p.workdays for p in people)
        avg_score = mean([t.score for t in done if t.score is not None])
        on_time_rate = percent(sum(1 for t in done if t.on_time), len(done))
        report_rate = percent(sum(p.reports for p in people), total_workdays)

        trend: list[KpiWeekDTO] = []
        week = start - timedelta(days=start.weekday())
        while week <= end:
            week_end = week + timedelta(days=7)
            trend.append(
                KpiWeekDTO(
                    week_start=week,
                    created=sum(1 for t in created if week <= local_day(t.created_at) < week_end),
                    done=sum(1 for t in done if week <= local_day(t.completed_at) < week_end),
                )
            )
            week = week_end

        overdue.sort(key=lambda t: (t.due_date, t.id))
        return TaskDashboardDTO(
            date_from=start,
            date_to=end,
            weights=config.current().kpi.weights(),
            totals=KpiTotalsDTO(
                created=len(created),
                done=len(done),
                cancelled=len(cancelled),
                open=len(open_now),
                overdue=len(overdue),
                in_review=sum(1 for t in open_now if t.status == TaskStatus.REVIEW),
                returned=sum(returned_by.values()),
                not_done=sum(not_done_by.values()),
                avg_score=avg_score,
                on_time_rate=on_time_rate,
                report_rate=report_rate,
                kpi=kpi_score(avg_score, on_time_rate, report_rate),
            ),
            status_counts={
                TaskStatus.TODO: sum(1 for t in open_now if t.status == TaskStatus.TODO),
                TaskStatus.IN_PROGRESS: sum(
                    1 for t in open_now if t.status == TaskStatus.IN_PROGRESS
                ),
                TaskStatus.RETURNED: sum(1 for t in open_now if t.status == TaskStatus.RETURNED),
                TaskStatus.REVIEW: sum(1 for t in open_now if t.status == TaskStatus.REVIEW),
                TaskStatus.DONE: len(done),
                TaskStatus.CANCELLED: len(cancelled),
            },
            trend=trend,
            people=people,
            overdue=[task_item(t) for t in overdue[: config.current().kpi.overdue_limit]],
        )
