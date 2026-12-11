"""Общие проверки вводимых данных."""

from src.config import settings

# ПИНФЛ (JShShIR): 14 цифр, последняя — контрольная: сумма первых 13 цифр
# с весами 7, 3, 1 (по кругу) по модулю 10.
PINFL_WEIGHTS = (7, 3, 1) * 5


def pinfl_check_digit(first13: str) -> int:
    return sum(int(d) * w for d, w in zip(first13, PINFL_WEIGHTS, strict=False)) % 10


def is_valid_pinfl(value: str | None) -> bool:
    """14 цифр и верная контрольная цифра."""
    if not value or len(value) != 14 or not value.isdigit():
        return False
    return pinfl_check_digit(value[:13]) == int(value[13])


def ensure_valid_pinfl(value: str | None, current: str | None = None) -> None:
    """Проверяет ПИНФЛ, введённый вручную. Уже сохранённый (не изменённый) не проверяется,
    чтобы старые записи можно было править; данные портала сюда не попадают."""
    if not value or value == current or settings.PINFL_CHECKSUM == "off":
        return
    if not is_valid_pinfl(value):
        from src.common.responses.exceptions import PinflChecksumException

        raise PinflChecksumException()
