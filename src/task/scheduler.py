"""Напоминания по задачам и отчётам (TASKS_SCHEDULER_ENABLED), раз в несколько минут.

В рабочий день по Ташкенту (часы, дни и включение — в настройках задач):
- с deadline_hour — «срок через N дней» и «просрочено» по открытым задачам;
- с report_hour — «напишите отчёт» тем, кто обязан и ещё не написал.
Каждое напоминание имеет ключ dedup_key, вставка ON CONFLICT DO NOTHING:
несколько процессов uvicorn и повторные тики не дублируют уведомления.
"""

import asyncio
import contextlib
import logging
from datetime import datetime, timedelta

from sqlalchemy import select

from src.config import settings
from src.database import async_session_maker
from src.task import config
from src.task.enums import OPEN_STATUSES, TASHKENT_TZ, NotificationType
from src.task.models.task_model import DailyReportORM, TaskORM
from src.task.services.common import (
    due_moment,
    is_workday,
    notify_once,
    reporting_user_ids,
    task_link,
)
from src.utils.db_manager import DBManager

logger = logging.getLogger(__name__)


async def remind(now: datetime | None = None, session_factory=async_session_maker) -> int:
    """Один проход; возвращает число созданных уведомлений."""
    now = (now or datetime.now(TASHKENT_TZ)).astimezone(TASHKENT_TZ)
    day = now.date()
    created = 0
    async with DBManager(session_factory=session_factory) as db:
        session = db.session
        reminders = (await config.load(session)).reminders
        if not reminders.enabled or not is_workday(day):
            return 0
        if now.hour >= reminders.deadline_hour and (
            reminders.deadline_enabled or reminders.overdue_enabled
        ):
            soon = day + timedelta(days=reminders.due_soon_days)
            tasks = await session.scalars(
                select(TaskORM).where(
                    TaskORM.status.in_([s.value for s in OPEN_STATUSES]),
                    TaskORM.due_date.is_not(None),
                    TaskORM.due_date <= soon,
                )
            )
            for task in tasks.unique():
                if due_moment(task.due_date, task.due_time) < now:
                    if not reminders.overdue_enabled:
                        continue
                    type_, key = NotificationType.TASK_OVERDUE, f"overdue:{task.id}:{day}"
                elif reminders.deadline_enabled and day < task.due_date <= soon:
                    type_, key = NotificationType.TASK_DUE_SOON, f"due:{task.id}:{task.due_date}"
                else:
                    continue
                params = {
                    "task_id": task.id,
                    "title": task.title,
                    "due_date": task.due_date.isoformat(),
                }
                if task.due_time is not None:
                    params["due_time"] = task.due_time.strftime("%H:%M")
                created += await notify_once(
                    session, task.assignee_id, type_, params, task_link(task.id), key
                )
        if reminders.report_enabled and now.hour >= reminders.report_hour:
            required = await reporting_user_ids(session)
            written = set(
                await session.scalars(
                    select(DailyReportORM.user_id).where(DailyReportORM.report_date == day)
                )
            )
            for user_id in required - written:
                created += await notify_once(
                    session,
                    user_id,
                    NotificationType.REPORT_MISSING,
                    {"date": day.isoformat()},
                    f"/tasks/report?date={day.isoformat()}",
                    f"report:{user_id}:{day}",
                )
        await db.commit()
    return created


async def run_scheduler() -> None:
    interval = max(settings.TASKS_SCHEDULER_INTERVAL_SECONDS, 30)
    while True:
        try:
            await remind()
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 — задача не должна умирать из-за одного сбоя
            logger.exception("Task reminders failed")
        await asyncio.sleep(interval)


@contextlib.asynccontextmanager
async def tasks_scheduler():
    task = asyncio.create_task(run_scheduler()) if settings.TASKS_SCHEDULER_ENABLED else None
    try:
        yield
    finally:
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
