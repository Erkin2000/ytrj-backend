"""Шифрование паспортных данных (Fernet: AES-128-CBC + HMAC-SHA256) ключом HR_ENCRYPTION_KEY."""

from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken

from src.common.responses.exceptions import HrEncryptionNotConfiguredException
from src.config import settings


@lru_cache(maxsize=4)
def _fernet(key: str) -> Fernet:
    try:
        return Fernet(key.encode())
    except (ValueError, TypeError) as exc:
        raise HrEncryptionNotConfiguredException(
            "HR_ENCRYPTION_KEY is not a valid Fernet key"
        ) from exc


def fernet() -> Fernet:
    if not settings.HR_ENCRYPTION_KEY:
        raise HrEncryptionNotConfiguredException()
    return _fernet(settings.HR_ENCRYPTION_KEY)


def encrypt(value: str | None) -> str | None:
    if value is None or value == "":
        return None
    return fernet().encrypt(value.encode()).decode()


def decrypt(value: str | None) -> str | None:
    if not value:
        return None
    try:
        return fernet().decrypt(value.encode()).decode()
    except InvalidToken as exc:
        raise HrEncryptionNotConfiguredException(
            "Passport data cannot be decrypted: HR_ENCRYPTION_KEY was changed"
        ) from exc


def mask(series_number: str | None) -> str | None:
    """AA1234567 → AA*****67."""
    if not series_number:
        return None
    if len(series_number) <= 4:
        return "*" * len(series_number)
    return series_number[:2] + "*" * (len(series_number) - 4) + series_number[-2:]
