from datetime import UTC, datetime

from src.application.mappers import actor
from src.utils.base_rep.mappers.base import DataMapper
from src.vacancy.enums import VacancyState, VacancyStatus
from src.vacancy.models.vacancy_model import VacancyORM
from src.vacancy.schemas.vacancy_schema import (
    VacancyDTO,
    VacancyPublicDTO,
    VacancyTranslationOutDTO,
)


def vacancy_state(model: VacancyORM, now: datetime | None = None) -> VacancyState:
    now = now or datetime.now(UTC)
    if model.status == VacancyStatus.DRAFT or model.publish_at is None:
        return VacancyState.DRAFT
    if model.publish_at > now:
        return VacancyState.SCHEDULED
    if model.expires_at is not None and model.expires_at <= now:
        return VacancyState.ARCHIVED
    return VacancyState.ACTIVE


def _common(model: VacancyORM) -> dict:
    return {
        "id": model.id,
        "translations": [
            VacancyTranslationOutDTO(language=t.language, title=t.title, description=t.description)
            for t in model.translations
        ],
        "department": model.department,
        "location": model.location,
        "employment_type": model.employment_type,
        "salary": model.salary,
        "contact_phone": model.contact_phone,
        "contact_email": model.contact_email,
        "apply_url": model.apply_url,
    }


class VacancyDataMapper(DataMapper):
    db_model = VacancyORM
    schema = VacancyDTO

    @classmethod
    def map_to_domain_entity(cls, data: VacancyORM) -> VacancyDTO:
        return VacancyDTO(
            **_common(data),
            state=vacancy_state(data),
            publish_at=data.publish_at,
            expires_at=data.expires_at,
            created_by=actor(data.created_by),
            updated_by=actor(data.updated_by),
            created_at=data.created_at,
            updated_at=data.updated_at,
        )

    @staticmethod
    def map_to_public(data: VacancyORM) -> VacancyPublicDTO:
        return VacancyPublicDTO(
            **_common(data),
            published_at=data.publish_at,
            expires_at=data.expires_at,
            archived=vacancy_state(data) == VacancyState.ARCHIVED,
        )
