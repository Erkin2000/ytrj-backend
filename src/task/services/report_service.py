"""Ежедневные отчёты: свой отчёт за день (с прогрессом по задачам), отчёты команды,
кто не написал, оценка и комментарий руководителя.

Писать можно за сегодня и за 3 прошедших дня (поздний отчёт помечается), только в рабочие дни.
Обязаны писать — у кого есть активная карточка в кадрах.
"""

from datetime import date, timedelta

from sqlalchemy import func, select

from src.account.models.user_model import UserORM
from src.account.schemas.user_schema import CurrentUserDTO
from src.application.mappers import actor
from src.common.responses.exceptions import (
    DailyReportDateException,
    DailyReportHoursRequiredException,
    DailyReportNotFoundException,
    DailyReportPlanRequiredException,
    DailyReportTaskException,
    PermissionDeniedException,
    TaskResultNoteRequiredException,
)
from src.task import config
from src.task.enums import TASHKENT_TZ, NotificationType, TaskStatus
from src.task.models.task_model import DailyReportItemORM, DailyReportORM, TaskORM
from src.task.schemas.task_schema import (
    DailyReportDayDTO,
    DailyReportDTO,
    DailyReportFilterDTO,
    DailyReportItemDTO,
    DailyReportReviewDTO,
    DailyReportSaveDTO,
    MissingReportDTO,
    MyDailyReportDTO,
    MyReportsFilterDTO,
)
from src.task.services.common import (
    department_user_ids,
    ensure_staff,
    hr_cards,
    is_workday,
    notify,
    person,
    reporting_user_ids,
    task_item,
    today,
    utcnow,
)
from src.task.services.task_service import TaskService
from src.utils.base_service import BaseService

WORKING_STATUSES = (TaskStatus.TODO, TaskStatus.IN_PROGRESS)


def report_dto(report: DailyReportORM) -> DailyReportDTO:
    written_on = report.created_at.astimezone(TASHKENT_TZ).date()
    return DailyReportDTO(
        id=report.id,
        user=actor(report.user),
        report_date=report.report_date,
        done_text=report.done_text,
        plan_text=report.plan_text,
        blockers=report.blockers,
        hours=report.hours,
        items=[
            DailyReportItemDTO(
                id=i.id,
                task_id=i.task_id,
                task_title=i.task_title,
                progress=i.progress,
                note=i.note,
                submitted=i.submitted,
            )
            for i in report.items
        ],
        late=written_on > report.report_date,
        reviewer_comment=report.reviewer_comment,
        rating=report.rating,
        rated_by=actor(report.rated_by),
        rated_at=report.rated_at,
        created_at=report.created_at,
        updated_at=report.updated_at,
    )


class DailyReportService(BaseService):
    def _editable(self, day: date) -> bool:
        current = today()
        return (
            is_workday(day)
            and current - timedelta(days=config.current().reports.editable_days) <= day <= current
        )

    async def _mine(self, user_id: int, day: date) -> DailyReportORM | None:
        return await self.db.session.scalar(
            select(DailyReportORM)
            .where(DailyReportORM.user_id == user_id, DailyReportORM.report_date == day)
            .execution_options(populate_existing=True)
        )

    async def _open_tasks(self, user_id: int) -> list[TaskORM]:
        rows = await self.db.session.scalars(
            select(TaskORM)
            .where(
                TaskORM.assignee_id == user_id,
                TaskORM.status.in_([s.value for s in WORKING_STATUSES]),
            )
            .order_by(TaskORM.due_date.asc().nulls_last(), TaskORM.id)
        )
        return list(rows.unique())

    # ---------- свой отчёт ----------

    async def get_mine(self, user: CurrentUserDTO, day: date) -> MyDailyReportDTO:
        ensure_staff(user)
        report = await self._mine(user.id, day)
        required = user.id in await reporting_user_ids(self.db.session)
        return MyDailyReportDTO(
            report_date=day,
            workday=is_workday(day),
            required=required,
            editable=self._editable(day),
            report=report_dto(report) if report else None,
            open_tasks=[task_item(t) for t in await self._open_tasks(user.id)],
        )

    async def save_mine(
        self, user: CurrentUserDTO, day: date, data: DailyReportSaveDTO
    ) -> MyDailyReportDTO:
        ensure_staff(user)
        if not self._editable(day):
            raise DailyReportDateException()
        rules = config.current()
        if rules.reports.require_plan and not (data.plan_text or "").strip():
            raise DailyReportPlanRequiredException()
        if rules.reports.require_hours and data.hours is None:
            raise DailyReportHoursRequiredException()

        tasks: dict[int, TaskORM] = {}
        if data.items:
            rows = await self.db.session.scalars(
                select(TaskORM).where(TaskORM.id.in_([i.task_id for i in data.items]))
            )
            tasks = {t.id: t for t in rows.unique()}
        for item in data.items:
            task = tasks.get(item.task_id)
            # В отчёт — только свои задачи; уже сданные в этом отчёте можно оставить как есть.
            if task is None or task.assignee_id != user.id:
                raise DailyReportTaskException()

        report = await self._mine(user.id, day)
        if report is None:
            report = DailyReportORM(user_id=user.id, report_date=day, done_text=data.done_text)
            self.db.session.add(report)
        report.done_text = data.done_text
        report.plan_text = data.plan_text or None
        report.blockers = data.blockers or None
        report.hours = data.hours

        previous = {i.task_id: i for i in report.items}
        report.items.clear()
        task_service = TaskService(self.db)
        for item in data.items:
            task = tasks[item.task_id]
            already_submitted = bool(previous.get(task.id) and previous[task.id].submitted)
            if task.status in WORKING_STATUSES:
                task_service.apply_progress(task, user, item.progress)
                if item.submit:
                    if rules.tasks.require_result_note and not (item.note or "").strip():
                        raise TaskResultNoteRequiredException()
                    task_service.apply_submit(task, user, item.note)
            elif not already_submitted and task.status != TaskStatus.REVIEW:
                raise DailyReportTaskException()
            report.items.append(
                DailyReportItemORM(
                    task_id=task.id,
                    task_title=task.title,
                    progress=task.progress,
                    note=item.note or None,
                    submitted=item.submit or already_submitted,
                )
            )
        await self.db.commit()
        return await self.get_mine(user, day)

    async def my_days(
        self, user: CurrentUserDTO, filters: MyReportsFilterDTO
    ) -> list[DailyReportDayDTO]:
        """Календарь своих отчётов: по дню — есть ли отчёт и его оценка."""
        ensure_staff(user)
        end = filters.date_to or today()
        start = filters.date_from or end - timedelta(days=29)
        if start > end or (end - start).days > 366:
            raise DailyReportDateException("Invalid period")
        rows = await self.db.session.scalars(
            select(DailyReportORM).where(
                DailyReportORM.user_id == user.id,
                DailyReportORM.report_date.between(start, end),
            )
        )
        by_day = {r.report_date: r for r in rows}
        account = await self.db.session.get(UserORM, user.id)
        if account is not None:
            # Days before the account existed are not shown as missing
            start = max(start, account.created_at.astimezone(TASHKENT_TZ).date())
        days: list[DailyReportDayDTO] = []
        day = end
        while day >= start:
            report = by_day.get(day)
            days.append(
                DailyReportDayDTO(
                    report_date=day,
                    workday=is_workday(day),
                    report_id=report.id if report else None,
                    rating=report.rating if report else None,
                )
            )
            day -= timedelta(days=1)
        return days

    async def get_one(self, user: CurrentUserDTO, report_id: int) -> DailyReportDTO:
        ensure_staff(user)
        report = await self.db.session.get(DailyReportORM, report_id)
        if report is None or (report.user_id != user.id and not user.has_permission("tasks.read")):
            raise DailyReportNotFoundException()
        return report_dto(report)

    # ---------- команда ----------

    async def get_page(
        self,
        user: CurrentUserDTO,
        filters: DailyReportFilterDTO,
        page: int | None,
        per_page: int | None,
    ) -> dict:
        ensure_staff(user)
        if not user.has_permission("tasks.read"):
            raise PermissionDeniedException()
        stmt = select(DailyReportORM)
        if filters.report_date:
            stmt = stmt.where(DailyReportORM.report_date == filters.report_date)
        if filters.user_id:
            stmt = stmt.where(DailyReportORM.user_id == filters.user_id)
        if filters.department_id:
            ids = await department_user_ids(self.db.session, filters.department_id)
            stmt = stmt.where(DailyReportORM.user_id.in_(ids))
        total = (
            await self.db.session.scalar(
                select(func.count()).select_from(stmt.order_by(None).subquery())
            )
            or 0
        )
        stmt = stmt.order_by(DailyReportORM.report_date.desc(), DailyReportORM.id.desc())
        if page and per_page:
            stmt = stmt.offset((page - 1) * per_page).limit(per_page)
        items = [report_dto(r) for r in await self.db.session.scalars(stmt)]
        return {
            "items": items,
            "pagination": {
                "page": page or 1,
                "per_page": per_page or total,
                "total": total,
                "pages": -(-total // per_page) if per_page else 1,
            },
        }

    async def missing(
        self, user: CurrentUserDTO, day: date, department_id: int | None
    ) -> list[MissingReportDTO]:
        """Кто обязан был написать отчёт за день и не написал (в выходной — никто)."""
        ensure_staff(user)
        if not user.has_permission("tasks.read"):
            raise PermissionDeniedException()
        if not is_workday(day):
            return []
        required = await reporting_user_ids(self.db.session)
        if department_id:
            required &= set(await department_user_ids(self.db.session, department_id))
        written = set(
            await self.db.session.scalars(
                select(DailyReportORM.user_id).where(DailyReportORM.report_date == day)
            )
        )
        ids = required - written
        if not ids:
            return []
        users = list(
            await self.db.session.scalars(
                select(UserORM).where(UserORM.id.in_(ids)).order_by(UserORM.full_name)
            )
        )
        cards = await hr_cards(self.db.session, ids)
        return [MissingReportDTO(user=person(u, cards.get(u.id))) for u in users]

    async def review(
        self, user: CurrentUserDTO, report_id: int, data: DailyReportReviewDTO
    ) -> DailyReportDTO:
        ensure_staff(user)
        report = await self.db.session.get(DailyReportORM, report_id)
        if report is None:
            raise DailyReportNotFoundException()
        can_comment = user.has_permission("tasks.update") or user.has_permission("tasks.approve")
        if not can_comment or report.user_id == user.id:
            raise PermissionDeniedException()
        fields = data.model_fields_set
        if "rating" in fields:
            if not user.has_permission("tasks.approve"):
                raise PermissionDeniedException()
            report.rating = data.rating
            report.rated_by_id = user.id if data.rating is not None else None
            report.rated_at = utcnow() if data.rating is not None else None
        if "comment" in fields:
            report.reviewer_comment = data.comment or None
        notify(
            self.db.session,
            [report.user_id],
            NotificationType.REPORT_REVIEWED,
            {
                "report_id": report.id,
                "date": report.report_date.isoformat(),
                "rating": report.rating,
                "by": user.full_name or user.username,
            },
            f"/tasks/report?date={report.report_date.isoformat()}",
            exclude=user.id,
        )
        await self.db.commit()
        report = await self.db.session.scalar(
            select(DailyReportORM)
            .where(DailyReportORM.id == report_id)
            .execution_options(populate_existing=True)
        )
        return report_dto(report)
