"""Текущие настройки задач для синхронного кода (рабочие дни, веса KPI и т. п.).

Каждый запрос к задачам и каждый проход планировщика перечитывает строку task_settings
(``load``), поэтому изменения видны во всех процессах uvicorn сразу.
"""

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from src.task.models.task_model import TaskSettingsORM
from src.task.schemas.settings_schema import TaskSettingsDTO

logger = logging.getLogger(__name__)
SETTINGS_ID = 1
_current = TaskSettingsDTO()


def current() -> TaskSettingsDTO:
    return _current


def parse(data: dict | None) -> TaskSettingsDTO:
    """Сохранённое — поверх значений по умолчанию; битая запись не роняет модуль."""
    try:
        return TaskSettingsDTO.model_validate(data or {})
    except ValueError:
        logger.exception("Invalid task_settings row, falling back to defaults")
        return TaskSettingsDTO()


def use(settings: TaskSettingsDTO) -> None:
    global _current
    _current = settings


async def load(session: AsyncSession) -> TaskSettingsDTO:
    row = await session.get(TaskSettingsORM, SETTINGS_ID, populate_existing=True)
    use(parse(row.data if row else None))
    return _current
