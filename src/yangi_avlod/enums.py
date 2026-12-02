from enum import StrEnum


class JoinRequestStatus(StrEnum):
    """Статус заявки «Yangi avlod tadbirkorlari» в работе маркетинга."""

    NEW = "NEW"  # только пришла с сайта
    CONTACTED = "CONTACTED"  # с человеком связались
    ACCEPTED = "ACCEPTED"  # принят в сообщество / направлен на обучение
    REJECTED = "REJECTED"  # отказ или не дозвонились
