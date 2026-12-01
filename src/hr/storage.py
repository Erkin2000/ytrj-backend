"""Файлы сотрудников на диске: MEDIA_PATH/hr/employees/<id>/ (закрытый каталог, отдаёт только API).

Проверки при загрузке:
- тип — только PDF, DOCX, XLSX, JPEG, PNG (макросы .docm/.xlsm и старые .doc/.xls — нет);
- сигнатура содержимого совпадает с типом, размер — не больше HR_FILE_MAX_SIZE_MB;
- DOCX / XLSX: архив читается, распакованный размер и число файлов ограничены (zip-бомба),
  нет vbaProject.bin и macroEnabled-типов (макросы), нет путей с «..» и абсолютных путей.
"""

import hashlib
import io
import secrets
import shutil
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import anyio
from fastapi import UploadFile

from src.common.responses.exceptions import HrFileTooLargeException, HrInvalidFileException
from src.config import settings

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
PDF = "application/pdf"
JPEG = "image/jpeg"
PNG = "image/png"

EXTENSIONS: dict[str, str] = {PDF: ".pdf", DOCX: ".docx", XLSX: ".xlsx", JPEG: ".jpg", PNG: ".png"}
SIGNATURES: dict[str, bytes] = {
    PDF: b"%PDF",
    DOCX: b"PK\x03\x04",
    XLSX: b"PK\x03\x04",
    JPEG: b"\xff\xd8\xff",
    PNG: b"\x89PNG\r\n\x1a\n",
}
# Обязательная часть пакета OOXML: без неё это не документ Word / Excel.
OOXML_MAIN_PART = {DOCX: "word/document.xml", XLSX: "xl/workbook.xml"}
IMAGE_TYPES = (JPEG, PNG)
OFFICE_TYPES = (DOCX, XLSX)


@dataclass(frozen=True)
class CheckedFile:
    content: bytes
    content_type: str
    file_name: str
    sha256: str

    @property
    def size(self) -> int:
        return len(self.content)


def safe_file_name(name: str | None, content_type: str) -> str:
    """Имя для заголовка Content-Disposition: без каталогов и управляющих символов."""
    base = Path(name or "").name
    base = "".join(ch for ch in base if ch.isprintable() and ch not in '\\/:*?"<>|').strip()
    stem = Path(base).stem[:200] or "file"
    return f"{stem}{EXTENSIONS[content_type]}"


def detect_type(upload_type: str | None, file_name: str | None) -> str | None:
    """Тип по content-type, при общем application/octet-stream — по расширению имени."""
    content_type = (upload_type or "").lower().split(";")[0].strip()
    if content_type in EXTENSIONS:
        return content_type
    suffix = Path(file_name or "").suffix.lower()
    for mime, ext in EXTENSIONS.items():
        if ext == suffix or (mime == JPEG and suffix == ".jpeg"):
            return mime
    return None


def check_ooxml(content: bytes, content_type: str) -> None:
    """Архив DOCX / XLSX: целостность, без макросов, без zip-бомбы и обхода путей."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(content))
    except zipfile.BadZipFile as exc:
        raise HrInvalidFileException("The file is damaged or is not a Word / Excel file") from exc
    with archive:
        entries = archive.infolist()
        if len(entries) > settings.HR_ZIP_MAX_ENTRIES:
            raise HrInvalidFileException("The document contains too many parts")
        total = sum(e.file_size for e in entries)
        if total > settings.HR_ZIP_MAX_UNCOMPRESSED_MB * 1024 * 1024:
            raise HrInvalidFileException("The document is too large when unpacked")
        names = set()
        for entry in entries:
            path = PurePosixPath(entry.filename)
            if path.is_absolute() or ".." in path.parts:
                raise HrInvalidFileException("The document contains unsafe paths")
            if (
                entry.file_size
                and entry.compress_size
                and entry.file_size / entry.compress_size > 200
            ):
                raise HrInvalidFileException("The document is too large when unpacked")
            names.add(entry.filename)
        if "[Content_Types].xml" not in names or OOXML_MAIN_PART[content_type] not in names:
            raise HrInvalidFileException("The file is not a Word / Excel document of this type")
        if any(name.lower().endswith("vbaproject.bin") for name in names):
            raise HrInvalidFileException("Documents with macros are not accepted")
        content_types = archive.read("[Content_Types].xml").decode("utf-8", "replace").lower()
        if "macroenabled" in content_types or "vbaproject" in content_types:
            raise HrInvalidFileException("Documents with macros are not accepted")


async def read_checked(upload: UploadFile, allowed: tuple[str, ...] | None = None) -> CheckedFile:
    """Читает загрузку и проверяет тип, размер, сигнатуру и структуру OOXML."""
    content_type = detect_type(upload.content_type, upload.filename)
    allowed_types = allowed or tuple(EXTENSIONS)
    if content_type is None or content_type not in allowed_types:
        received = upload.content_type or Path(upload.filename or "").suffix or "unknown"
        raise HrInvalidFileException(f"{HrInvalidFileException.message}; received: {received}")

    max_size = settings.HR_FILE_MAX_SIZE_MB * 1024 * 1024
    content = await upload.read(max_size + 1)
    if len(content) > max_size:
        raise HrFileTooLargeException(
            f"File is too large. Maximum size is {settings.HR_FILE_MAX_SIZE_MB} MB"
        )
    if not content:
        raise HrInvalidFileException("Empty file")
    if not content.startswith(SIGNATURES[content_type]):
        raise HrInvalidFileException(f"File content does not match its type ({content_type})")
    if content_type in OFFICE_TYPES:
        await anyio.to_thread.run_sync(check_ooxml, content, content_type)

    return CheckedFile(
        content=content,
        content_type=content_type,
        file_name=safe_file_name(upload.filename, content_type),
        sha256=hashlib.sha256(content).hexdigest(),
    )


class HrFileStorage:
    @property
    def root(self) -> Path:
        return settings.media_dir

    def _employee_dir(self, employee_id: int) -> Path:
        return self.root / "hr" / "employees" / str(employee_id)

    async def save(self, employee_id: int, checked: CheckedFile) -> str:
        directory = self._employee_dir(employee_id)
        await anyio.to_thread.run_sync(lambda: directory.mkdir(parents=True, exist_ok=True))
        path = directory / f"{secrets.token_hex(16)}{EXTENSIONS[checked.content_type]}"
        await anyio.to_thread.run_sync(path.write_bytes, checked.content)
        return path.relative_to(self.root).as_posix()

    def absolute_path(self, storage_path: str) -> Path:
        path = (self.root / storage_path).resolve()
        if not path.is_relative_to(self.root.resolve()):
            raise HrInvalidFileException("Invalid file path")
        return path

    async def delete(self, storage_path: str | None) -> None:
        if not storage_path:
            return
        path = self.absolute_path(storage_path)
        await anyio.to_thread.run_sync(lambda: path.unlink(missing_ok=True))

    async def delete_employee_dir(self, employee_id: int) -> None:
        directory = self._employee_dir(employee_id)
        await anyio.to_thread.run_sync(lambda: shutil.rmtree(directory, ignore_errors=True))
