from enum import StrEnum


class JoinRequestStatus(StrEnum):
    """Статус заявки «Yangi avlod tadbirkorlari» в работе маркетинга."""

    NEW = "NEW"  # только пришла с сайта
    CONTACTED = "CONTACTED"  # с человеком связались
    ACCEPTED = "ACCEPTED"  # принят в сообщество / направлен на обучение
    REJECTED = "REJECTED"  # отказ или не дозвонились


class Gender(StrEnum):
    MALE = "MALE"
    FEMALE = "FEMALE"


class Region(StrEnum):
    """14 регионов: Ташкент (город и область), 12 областей и Каракалпакстан."""

    TASHKENT_CITY = "TASHKENT_CITY"
    TASHKENT = "TASHKENT"
    ANDIJAN = "ANDIJAN"
    FERGANA = "FERGANA"
    NAMANGAN = "NAMANGAN"
    SIRDARYO = "SIRDARYO"
    JIZZAKH = "JIZZAKH"
    SAMARKAND = "SAMARKAND"
    NAVOIY = "NAVOIY"
    BUKHARA = "BUKHARA"
    KHOREZM = "KHOREZM"
    KARAKALPAKSTAN = "KARAKALPAKSTAN"
    KASHKADARYA = "KASHKADARYA"
    SURKHANDARYA = "SURKHANDARYA"


class BusinessRole(StrEnum):
    """Роль в бизнесе: основатель, наёмный руководитель, инвестор, автор идеи, другое."""

    FOUNDER = "FOUNDER"
    HIRED_MANAGER = "HIRED_MANAGER"
    INVESTOR = "INVESTOR"
    IDEA_OWNER = "IDEA_OWNER"
    OTHER = "OTHER"


class BusinessForm(StrEnum):
    """Форма бизнеса: ООО (MChJ), ИП (YaTT), самозанятый, другое."""

    LLC = "LLC"
    SOLE_PROPRIETOR = "SOLE_PROPRIETOR"
    SELF_EMPLOYED = "SELF_EMPLOYED"
    OTHER = "OTHER"
