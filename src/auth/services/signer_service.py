"""Подтверждение личности при подписании бюллетеня или акта.

Обычный режим: одноразовый code моста E-IMZO меняется на сертификат, ПИНФЛ
сертификата должен совпасть с ПИНФЛ пользователя.

``PASSWORD_ONLY_MODE`` (стенд для тестирования кибербезопасности): вместо ключа
пользователь вводит свой пароль; «сертификат» собирается из профиля пользователя
(serial_number ``PASSWORD``), чтобы подпись хранилась в тех же полях.
"""

import asyncio

from src.account.models.user_model import UserORM
from src.auth.schemas.auth_schema import EimzoCertificateDTO
from src.auth.services.eimzo_service import EimzoService
from src.auth.services.password_service import verify_password
from src.common.responses.exceptions import (
    EimzoSignerMismatchException,
    InvalidSignPasswordException,
    SignCodeRequiredException,
    SignPasswordRequiredException,
)
from src.config import settings

PASSWORD_SERIAL = "PASSWORD"


async def confirm_signer(
    person: UserORM,
    *,
    code: str | None,
    password: str | None,
    eimzo: EimzoService | None = None,
) -> EimzoCertificateDTO:
    """Проверяет, что подписывает сам ``person``; возвращает данные «сертификата»."""
    if settings.PASSWORD_ONLY_MODE:
        if not password:
            raise SignPasswordRequiredException()
        is_valid = await asyncio.to_thread(verify_password, password, person.hashed_password)
        if not is_valid:
            raise InvalidSignPasswordException()
        if not person.pinfl:
            raise EimzoSignerMismatchException()
        return EimzoCertificateDTO(
            pinfl=person.pinfl,
            full_name=person.full_name,
            serial_number=PASSWORD_SERIAL,
            request_id="password",
        )

    if not code:
        raise SignCodeRequiredException()
    certificate = await (eimzo or EimzoService()).verify_code(code)
    if not person.pinfl or certificate.pinfl != person.pinfl:
        raise EimzoSignerMismatchException()
    return certificate
