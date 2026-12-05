"""«Yangi avlod tadbirkorlari»: заявки «Bizga qo'shiling» со страницы сайта.

Сайт отправляет заявку без авторизации (`POST /public/yangi-avlod/requests`); отдел
маркетинга смотрит и обрабатывает их в админке (права yangi_avlod.*).
"""

from typing import Annotated

from fastapi import APIRouter, Depends

from src.common.dependencies import CurrentUserDep, DBDep, PaginationDep, require_permission
from src.common.responses.exceptions import YangiAvlodRequestNotFoundException
from src.common.responses.response import ResponseBuilder
from src.common.swagger.responses import (
    COMMON_ERRORS,
    PUBLIC_ERRORS,
    error_examples,
    paginated_example,
    success_example,
)
from src.rbac.permissions import Action, Module
from src.yangi_avlod.schemas.join_request_schema import (
    JoinRequestCreateDTO,
    JoinRequestFilterDTO,
    JoinRequestUpdateDTO,
)
from src.yangi_avlod.services.join_request_service import YangiAvlodService

TAG_PUBLIC = "«Yangi avlod tadbirkorlari»: сайт"
TAG_ADMIN = "«Yangi avlod tadbirkorlari»: заявки (маркетинг)"

public_router = APIRouter(prefix="/public/yangi-avlod", tags=[TAG_PUBLIC])
router = APIRouter(prefix="/marketing/yangi-avlod/requests", tags=[TAG_ADMIN])
FilterDep = Annotated[JoinRequestFilterDTO, Depends()]


def perm(action: Action):
    return Depends(require_permission(Module.YANGI_AVLOD, action))


REQUEST = {
    "id": 7,
    "full_name": "Aliyev Vali",
    "birth_date": "2001-05-14",
    "gender": "MALE",
    "phone": "+998901234567",
    "region": "SAMARKAND",
    "business_name": "Vali Textile",
    "business_role": "FOUNDER",
    "business_role_other": None,
    "activity_field": "Tikuvchilik",
    "product_description": "Bolalar kiyimlari tikamiz, oyiga 2 000 dona, 5 ta xodim.",
    "business_form": "SOLE_PROPRIETOR",
    "business_form_other": None,
    "about_self": None,
    "language": "uz",
    "status": "NEW",
    "note": None,
    "updated_by": None,
    "created_at": "2026-12-02T09:00:00Z",
    "updated_at": "2026-12-02T09:00:00Z",
}
COUNTS = {"total": 12, "NEW": 5, "CONTACTED": 4, "ACCEPTED": 2, "REJECTED": 1}
NOT_FOUND = {404: error_examples(YangiAvlodRequestNotFoundException)}


@public_router.post(
    "/requests",
    status_code=201,
    summary="Отправить заявку «Bizga qo'shiling»",
    description=(
        "Без авторизации. Анкета: имя и фамилия, дата рождения (14–100 лет), пол, телефон "
        "+998XXXXXXXXX, регион, название бизнеса (необязательно), роль, направление, "
        "описание продукции или услуг (10–2000 символов), форма бизнеса. Для OTHER нужен "
        "свой вариант в `*_other`. Повтор с того же телефона в течение суток обновляет "
        "необработанную заявку. Поле `website` должно быть пустым. Пока на сайте старая "
        "форма, принимаются и `about_self` + `about_business` без полей анкеты."
    ),
    responses={201: success_example(None, "Request received."), **PUBLIC_ERRORS},
)
async def submit_request(data: JoinRequestCreateDTO, db: DBDep):
    await YangiAvlodService(db).submit(data)
    return ResponseBuilder.success(message="Request received.", status_code=201)


@router.get(
    "",
    summary="Заявки «Yangi avlod»: сначала новые по дате",
    description="Фильтры по статусу и региону; поиск по имени, названию бизнеса или цифрам телефона. По умолчанию 20 на странице.",
    dependencies=[perm(Action.READ)],
    responses={200: paginated_example(REQUEST, "Requests retrieved."), **COMMON_ERRORS},
)
async def get_requests(db: DBDep, pagination: PaginationDep, filters: FilterDep):
    data = await YangiAvlodService(db).get_page(filters, pagination.page, pagination.per_page)
    return ResponseBuilder.success(data=data, message="Requests retrieved.")


@router.get(
    "/counts",
    summary="Число заявок «Yangi avlod» по статусам",
    dependencies=[perm(Action.READ)],
    responses={200: success_example(COUNTS, "Counts retrieved."), **COMMON_ERRORS},
)
async def get_request_counts(db: DBDep):
    data = await YangiAvlodService(db).get_counts()
    return ResponseBuilder.success(data=data, message="Counts retrieved.")


@router.get(
    "/{request_id}",
    summary="Заявка «Yangi avlod» по ID",
    dependencies=[perm(Action.READ)],
    responses={200: success_example(REQUEST, "Request found."), **COMMON_ERRORS, **NOT_FOUND},
)
async def get_request(request_id: int, db: DBDep):
    data = await YangiAvlodService(db).get_detail(request_id)
    return ResponseBuilder.success(data=data, message="Request found.")


@router.patch(
    "/{request_id}",
    summary="Изменить статус или заметку заявки «Yangi avlod»",
    description="Передаются только изменяемые поля; `null` или пустая строка в `note` очищает заметку.",
    dependencies=[perm(Action.UPDATE)],
    responses={
        200: success_example({**REQUEST, "status": "CONTACTED"}, "Request updated."),
        **COMMON_ERRORS,
        **NOT_FOUND,
    },
)
async def update_request(
    request_id: int, data: JoinRequestUpdateDTO, db: DBDep, user: CurrentUserDep
):
    request = await YangiAvlodService(db).update(user, request_id, data)
    return ResponseBuilder.success(data=request, message="Request updated.")


@router.delete(
    "/{request_id}",
    summary="Удалить заявку «Yangi avlod»",
    dependencies=[perm(Action.DELETE)],
    responses={200: success_example(None, "Request deleted."), **COMMON_ERRORS, **NOT_FOUND},
)
async def delete_request(request_id: int, db: DBDep):
    await YangiAvlodService(db).delete(request_id)
    return ResponseBuilder.success(message="Request deleted.")
