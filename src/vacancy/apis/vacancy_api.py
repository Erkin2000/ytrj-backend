"""Вакансии Фонда: лента на сайте (активные и архив) и ведение в админке."""

from typing import Annotated

from fastapi import APIRouter, Depends

from src.common.dependencies import CurrentUserDep, DBDep, PaginationDep, require_permission
from src.common.responses.exceptions import VacancyNotFoundException, VacancyScheduleException
from src.common.responses.response import ResponseBuilder
from src.common.swagger.responses import (
    COMMON_ERRORS,
    PUBLIC_ERRORS,
    error_examples,
    paginated_example,
    success_example,
)
from src.rbac.permissions import Action, Module
from src.vacancy.schemas.vacancy_schema import (
    VACANCY_TRANSLATIONS_EXAMPLE,
    VacancyCreateDTO,
    VacancyFilterDTO,
    VacancyPublicFilterDTO,
    VacancyUpdateDTO,
)
from src.vacancy.services.vacancy_service import VacancyService

FIELDS_EXAMPLE = {
    "translations": VACANCY_TRANSLATIONS_EXAMPLE,
    "department": "Moliya boshqarmasi",
    "location": "Toshkent sh.",
    "employment_type": "FULL_TIME",
    "salary": "Kelishiladi",
    "contact_phone": "+998712000000",
    "contact_email": "hr@yoshlarfondi.uz",
    "apply_url": None,
}
PUBLIC_EXAMPLE = {
    "id": 3,
    **FIELDS_EXAMPLE,
    "published_at": "2026-12-06T05:00:00Z",
    "expires_at": "2026-12-11T05:00:00Z",
    "archived": False,
}
VACANCY_EXAMPLE = {
    "id": 3,
    **FIELDS_EXAMPLE,
    "state": "ACTIVE",
    "publish_at": "2026-12-06T05:00:00Z",
    "expires_at": "2026-12-11T05:00:00Z",
    "created_by": {"id": 12, "full_name": "Marketing Operator", "username": "marketing1"},
    "updated_by": {"id": 12, "full_name": "Marketing Operator", "username": "marketing1"},
    "created_at": "2026-12-06T05:00:00Z",
    "updated_at": "2026-12-06T05:00:00Z",
}
NOT_FOUND = {404: error_examples(VacancyNotFoundException)}
SCHEDULE_ERRORS = {400: error_examples(VacancyScheduleException)}

public_router = APIRouter(prefix="/vacancies", tags=["Вакансии: сайт"])
router = APIRouter(prefix="/marketing/vacancies", tags=["Вакансии: управление"])

# ---------- сайт ----------


@public_router.get(
    "",
    summary="Вакансии на сайте: активные или архив",
    description=(
        "Без авторизации. Вакансия активна 5 дней после публикации, затем уходит в архив "
        "(`archived=true`). Активные — новые сверху, архив — по дате окончания."
    ),
    responses={200: paginated_example(PUBLIC_EXAMPLE, "Vacancies retrieved."), **PUBLIC_ERRORS},
)
async def get_public_vacancies(
    db: DBDep, pagination: PaginationDep, filters: Annotated[VacancyPublicFilterDTO, Depends()]
):
    data = await VacancyService(db).get_public_page(
        filters.archived, pagination.page, pagination.per_page
    )
    return ResponseBuilder.success(data=data, message="Vacancies retrieved.")


@public_router.get(
    "/{vacancy_id}",
    summary="Вакансия для сайта (активная или архивная)",
    description="Без авторизации. Черновик и ещё не опубликованная — 404.",
    responses={
        200: success_example(PUBLIC_EXAMPLE, "Vacancy found."),
        **PUBLIC_ERRORS,
        **NOT_FOUND,
    },
)
async def get_public_vacancy(vacancy_id: int, db: DBDep):
    data = await VacancyService(db).get_public_detail(vacancy_id)
    return ResponseBuilder.success(data=data, message="Vacancy found.")


# ---------- управление ----------

read_dep = Depends(require_permission(Module.VACANCIES, Action.READ))
create_dep = Depends(require_permission(Module.VACANCIES, Action.CREATE))
update_dep = Depends(require_permission(Module.VACANCIES, Action.UPDATE))
delete_dep = Depends(require_permission(Module.VACANCIES, Action.DELETE))


@router.get(
    "",
    summary="Все вакансии: черновики, отложенные, на сайте и архив",
    description="Фильтры: `state`, `search` (по названию).",
    dependencies=[read_dep],
    responses={200: paginated_example(VACANCY_EXAMPLE, "Vacancies retrieved."), **COMMON_ERRORS},
)
async def get_vacancies(
    db: DBDep, pagination: PaginationDep, filters: Annotated[VacancyFilterDTO, Depends()]
):
    data = await VacancyService(db).get_page(filters, pagination.page, pagination.per_page)
    return ResponseBuilder.success(data=data, message="Vacancies retrieved.")


@router.post(
    "",
    status_code=201,
    summary="Создать вакансию: сейчас на 5 дней, в выбранное время или черновик",
    dependencies=[create_dep],
    responses={
        201: success_example(VACANCY_EXAMPLE, "Vacancy created."),
        **COMMON_ERRORS,
        **SCHEDULE_ERRORS,
    },
)
async def create_vacancy(data: VacancyCreateDTO, db: DBDep, user: CurrentUserDep):
    vacancy = await VacancyService(db).create(user, data)
    return ResponseBuilder.success(data=vacancy, message="Vacancy created.", status_code=201)


@router.get(
    "/{vacancy_id}",
    summary="Вакансия по ID",
    dependencies=[read_dep],
    responses={
        200: success_example(VACANCY_EXAMPLE, "Vacancy found."),
        **COMMON_ERRORS,
        **NOT_FOUND,
    },
)
async def get_vacancy(vacancy_id: int, db: DBDep):
    data = await VacancyService(db).get_detail(vacancy_id)
    return ResponseBuilder.success(data=data, message="Vacancy found.")


@router.patch(
    "/{vacancy_id}",
    summary="Изменить вакансию, опубликовать снова, снять или отправить в архив",
    description=(
        "`status=ACTIVE` — опубликовать сейчас на 5 дней (у вакансии, которая уже на сайте, "
        "срок не меняется; архивная публикуется снова); `SCHEDULED` + `publish_at` — отложить; "
        "`DRAFT` — снять в черновик; `ARCHIVED` — сразу в архив."
    ),
    dependencies=[update_dep],
    responses={
        200: success_example(VACANCY_EXAMPLE, "Vacancy updated."),
        **COMMON_ERRORS,
        **NOT_FOUND,
        **SCHEDULE_ERRORS,
    },
)
async def update_vacancy(vacancy_id: int, data: VacancyUpdateDTO, db: DBDep, user: CurrentUserDep):
    vacancy = await VacancyService(db).update(user, vacancy_id, data)
    return ResponseBuilder.success(data=vacancy, message="Vacancy updated.")


@router.delete(
    "/{vacancy_id}",
    summary="Удалить вакансию",
    description="Чтобы убрать с сайта, но сохранить в архиве, передайте `status=ARCHIVED`.",
    dependencies=[delete_dep],
    responses={200: success_example(None, "Vacancy deleted."), **COMMON_ERRORS, **NOT_FOUND},
)
async def delete_vacancy(vacancy_id: int, db: DBDep):
    await VacancyService(db).delete(vacancy_id)
    return ResponseBuilder.success(message="Vacancy deleted.")
