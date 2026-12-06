from datetime import timedelta
from enum import StrEnum

# Сколько вакансия висит на сайте после публикации; потом уходит в архив сама.
ACTIVE_PERIOD = timedelta(days=5)


class VacancyStatus(StrEnum):
    """Хранимый статус. Опубликованная вакансия показывается на сайте с `publish_at`
    до `expires_at`, после — в архиве сайта. Отдельного задания не нужно: состояние
    считается по времени."""

    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"


class VacancyState(StrEnum):
    """Что видят сотрудники и сайт: черновик, ждёт публикации, на сайте или в архиве."""

    DRAFT = "DRAFT"
    SCHEDULED = "SCHEDULED"
    ACTIVE = "ACTIVE"
    ARCHIVED = "ARCHIVED"


class EmploymentType(StrEnum):
    FULL_TIME = "FULL_TIME"
    PART_TIME = "PART_TIME"
    REMOTE = "REMOTE"
    INTERNSHIP = "INTERNSHIP"
    CONTRACT = "CONTRACT"  # договор ГПХ
