"""Похожие личности: один человек под двумя учётками (опечатка в ПИНФЛ, другой телефон).

Чистые функции без БД: нормализация Ф.И.О. и телефона, расстояние между ПИНФЛ
и причины, по которым две записи считаются одним человеком.
"""

import re
from enum import StrEnum

# Кириллица (русская и узбекская) -> узбекская латиница: имена в договорах, на портале
# и в кадрах пишутся по-разному.
_CYRILLIC = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo", "ж": "j",
    "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o",
    "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "x", "ц": "ts",
    "ч": "ch", "ш": "sh", "щ": "sh", "ъ": "", "ы": "i", "ь": "", "э": "e", "ю": "yu",
    "я": "ya", "ў": "o", "ғ": "g", "қ": "q", "ҳ": "h",
}  # fmt: skip
_APOSTROPHES = re.compile(r"[‘’ʻʼ`´']")
_NON_LETTERS = re.compile(r"[^a-z]+")


class MatchReason(StrEnum):
    PINFL_SAME = "PINFL_SAME"
    # ПИНФЛ почти совпадает: та же дата рождения и пол (первые 7 цифр) или отличается
    # одной-двумя цифрами (замена, пропуск, перестановка соседних).
    PINFL_NEAR = "PINFL_NEAR"
    # Совпадают фамилия и имя (отчество часто пишут с ошибками).
    NAME = "NAME"
    PHONE = "PHONE"


def fold_name(value: str | None) -> list[str]:
    """«MAMADIYEV Erkin Shovqiddinov o‘g‘li» -> ["mamadiyev", "erkin", "shovqiddinov", "ogli"]."""
    if not value:
        return []
    text = "".join(_CYRILLIC.get(ch, ch) for ch in value.lower())
    text = _APOSTROPHES.sub("", text)
    return [token for token in _NON_LETTERS.split(text) if token]


def name_key(value: str | None) -> frozenset[str] | None:
    """Фамилия и имя без учёта порядка: «Erkin Mamadiyev» == «Mamadiyev Erkin»."""
    tokens = fold_name(value)
    if len(tokens) < 2:
        return None
    return frozenset(tokens[:2])


def phone_key(value: str | None) -> str | None:
    """Последние 9 цифр: +998 90 123-45-67, 998901234567 и 901234567 — один номер."""
    digits = re.sub(r"\D", "", value or "")
    return digits[-9:] if len(digits) >= 9 else None


def pinfl_distance(a: str, b: str, limit: int = 2) -> int:
    """Расстояние Дамерау–Левенштейна (с перестановкой соседних) с отсечкой: > limit -> limit+1."""
    if a == b:
        return 0
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    prev2: list[int] = []
    prev = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        cur = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                cur[j] = min(cur[j], prev2[j - 2] + 1)
        if min(cur) > limit:
            return limit + 1
        prev2, prev = prev, cur
    return min(prev[len(b)], limit + 1)


def pinfl_near(a: str, b: str) -> bool:
    """Та же дата рождения и пол (первые 7 цифр) или 1–2 правки.

    Пример: 51305016520062 и 51305010165200 — дата рождения одна, хвост сдвинут."""
    return a[:7] == b[:7] or pinfl_distance(a, b) <= 2


def match_reasons(
    a_pinfl: str | None,
    a_name: str | None,
    a_phone: str | None,
    b_pinfl: str | None,
    b_name: str | None,
    b_phone: str | None,
) -> list[MatchReason]:
    """Почему две записи похожи на одного человека. Пусто — не похожи.

    Только совпадение телефона без имени или ПИНФЛ не считается: номер мог перейти
    к другому человеку."""
    reasons: list[MatchReason] = []
    if a_pinfl and b_pinfl:
        if a_pinfl == b_pinfl:
            reasons.append(MatchReason.PINFL_SAME)
        elif pinfl_near(a_pinfl, b_pinfl):
            reasons.append(MatchReason.PINFL_NEAR)
    a_key, b_key = name_key(a_name), name_key(b_name)
    if a_key and a_key == b_key:
        reasons.append(MatchReason.NAME)
    a_ph, b_ph = phone_key(a_phone), phone_key(b_phone)
    if a_ph and a_ph == b_ph:
        reasons.append(MatchReason.PHONE)
    if reasons == [MatchReason.PHONE]:
        return []
    # Близкий ПИНФЛ без совпадения имени — скорее всего разные люди
    # с одной датой рождения.
    if reasons == [MatchReason.PINFL_NEAR]:
        return []
    return reasons


def is_strong(reasons: list[MatchReason]) -> bool:
    """Сильное совпадение — почти наверняка один человек; одно имя — возможно, тёзки."""
    found = set(reasons)
    return MatchReason.PINFL_SAME in found or (
        MatchReason.NAME in found and bool(found & {MatchReason.PINFL_NEAR, MatchReason.PHONE})
    )
