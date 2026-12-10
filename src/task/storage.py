"""Файлы задач: в закрытом каталоге media/tasks/<id>/, проверка как у кадровых файлов."""

import secrets
import shutil
from pathlib import Path

import anyio

from src.common.responses.exceptions import HrInvalidFileException
from src.config import settings
from src.hr.storage import EXTENSIONS, CheckedFile


class TaskFileStorage:
    @property
    def root(self) -> Path:
        return settings.media_dir

    def _task_dir(self, task_id: int) -> Path:
        return self.root / "tasks" / str(task_id)

    async def save(self, task_id: int, checked: CheckedFile) -> str:
        directory = self._task_dir(task_id)
        await anyio.to_thread.run_sync(lambda: directory.mkdir(parents=True, exist_ok=True))
        path = directory / f"{secrets.token_hex(16)}{EXTENSIONS[checked.content_type]}"
        await anyio.to_thread.run_sync(path.write_bytes, checked.content)
        return path.relative_to(self.root).as_posix()

    def absolute_path(self, storage_path: str) -> Path:
        path = (self.root / storage_path).resolve()
        if not path.is_relative_to(self.root.resolve()):
            raise HrInvalidFileException("Invalid file path")
        return path

    async def delete(self, storage_path: str) -> None:
        path = self.absolute_path(storage_path)
        await anyio.to_thread.run_sync(lambda: path.unlink(missing_ok=True))

    async def delete_task_dir(self, task_id: int) -> None:
        directory = self._task_dir(task_id)
        await anyio.to_thread.run_sync(lambda: shutil.rmtree(directory, ignore_errors=True))
