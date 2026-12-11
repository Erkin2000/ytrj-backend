"""Договоры исполнителей: ведёт Фонд; исполнитель видит свои (`/my/contracts`)."""

from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Request, UploadFile
from fastapi.responses import Response

from src.account.services.identity_match_service import IdentityMatchService
from src.act.apis.examples import CONTRACT, PEOPLE
from src.act.schemas.act_schema import (
    ContractCreateDTO,
    ContractFilterDTO,
    ContractOnboardDTO,
    ContractUpdateDTO,
)
from src.act.services.contract_onboarding_service import DOCX_TYPE, ContractOnboardingService
from src.act.services.contract_service import ContractService
from src.common.dependencies import (
    CurrentUserDep,
    DBDep,
    PaginationDep,
    require_any_permission,
    require_permission,
)
from src.common.responses.exceptions import (
    ContractApproverException,
    ContractContractorException,
    ContractDatesException,
    ContractDocxInvalidException,
    ContractInUseException,
    ContractNotFoundException,
    ContractNumberTakenException,
    ContractorPinflStaffException,
    HrEncryptionNotConfiguredException,
)
from src.common.responses.response import ResponseBuilder
from src.common.swagger.responses import (
    COMMON_ERRORS,
    READ_ERRORS,
    error_examples,
    paginated_example,
    success_example,
)
from src.rbac.permissions import Action, Module

router = APIRouter(prefix="/contracts", tags=["Договоры исполнителей"])
my_router = APIRouter(prefix="/my/contracts", tags=["Мои акты выполненных работ"])

FilterDep = Annotated[ContractFilterDTO, Depends()]
NOT_FOUND = {404: error_examples(ContractNotFoundException)}
ONBOARD_PERMISSIONS = [
    Depends(require_permission(Module.CONTRACTS, Action.CREATE)),
    Depends(require_permission(Module.HR_EMPLOYEES, Action.CREATE)),
    Depends(require_permission(Module.HR_PII, Action.UPDATE)),
]
DOCX_RESPONSE = {200: {"content": {DOCX_TYPE: {}}, "description": ".docx"}}


def client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.get(
    "",
    summary="Договоры: поиск по номеру и исполнителю, фильтр по статусу",
    dependencies=[Depends(require_permission(Module.CONTRACTS, Action.READ))],
    responses={200: paginated_example(CONTRACT), **READ_ERRORS},
)
async def get_contracts(db: DBDep, pagination: PaginationDep, filters: FilterDep):
    data = await ContractService(db).get_list(filters, pagination.page, pagination.per_page)
    return ResponseBuilder.success(data=data, message="Contracts retrieved.")


@router.get(
    "/people",
    summary="Кого можно выбрать в договоре: исполнители и подписывающие руководители",
    description=(
        "`contractors` — активные пользователи с ролью CONTRACTOR и ПИНФЛ; `approvers` — "
        "сотрудники с правом act_signing.approve и ПИНФЛ."
    ),
    dependencies=[Depends(require_any_permission("contracts.create", "contracts.update"))],
    responses={200: success_example(PEOPLE, "People retrieved."), **READ_ERRORS},
)
async def get_people(db: DBDep):
    data = await ContractService(db).people()
    return ResponseBuilder.success(data=data, message="People retrieved.")


@router.post(
    "",
    status_code=201,
    summary="Создать договор с исполнителем",
    description=(
        "Имена в акте (`contractor_name`, `approver_name`) по умолчанию берутся из Ф.И.О.: "
        "фамилия и имя («Ahmadjonov Ziyodbek»)."
    ),
    dependencies=[Depends(require_permission(Module.CONTRACTS, Action.CREATE))],
    responses={
        201: success_example(CONTRACT, "Contract created."),
        **COMMON_ERRORS,
        400: error_examples(
            ContractDatesException, ContractContractorException, ContractApproverException
        ),
        409: error_examples(ContractNumberTakenException),
    },
)
async def create_contract(data: ContractCreateDTO, db: DBDep, user: CurrentUserDep):
    result = await ContractService(db).create(data, user)
    return ResponseBuilder.success(data=result, message="Contract created.", status_code=201)


@router.post(
    "/parse-docx",
    summary="Разобрать готовый договор (.docx): поля исполнителя и договора для проверки",
    description=(
        "Файл, заполненный по шаблону договора ГПД Фонда. Ничего не сохраняет: возвращает "
        "найденные поля, `missing` — чего в файле нет, и есть ли уже учётка или карточка "
        "в кадрах с этим ПИНФЛ."
    ),
    dependencies=ONBOARD_PERMISSIONS,
    responses={**COMMON_ERRORS, 400: error_examples(ContractDocxInvalidException)},
)
async def parse_contract_docx(db: DBDep, file: Annotated[UploadFile, File()]):
    data = await ContractOnboardingService(db).parse(file)
    return ResponseBuilder.success(data=data, message="Contract parsed.")


@router.get(
    "/onboard/similar",
    summary="Похожие учётки перед регистрацией исполнителя",
    description=(
        "Учётки, которые могут принадлежать тому же человеку: тот же или близкий ПИНФЛ, та же "
        "фамилия и имя, тот же телефон. `strong` — почти наверняка тот же человек: тогда "
        "регистрация без `existing_user_id` или `confirm_new` вернёт 409."
    ),
    dependencies=ONBOARD_PERMISSIONS,
    responses=COMMON_ERRORS,
)
async def similar_contractors(
    db: DBDep,
    pinfl: str | None = None,
    full_name: str | None = None,
    phone: str | None = None,
):
    data = await IdentityMatchService(db).find_similar(
        pinfl=pinfl, full_name=full_name, phone=phone
    )
    return ResponseBuilder.success(data=data, message="Similar users retrieved.")


@router.post(
    "/onboard",
    status_code=201,
    summary="Новый исполнитель с договором: учётка, карточка ФХШ с паспортом и договор",
    description=(
        "Учётка (роль CONTRACTOR, вход через YIA Portal по ПИНФЛ) и карточка в кадрах с тем же "
        "ПИНФЛ переиспользуются. Задачи (`tasks`) — таблица приложения к договору."
    ),
    dependencies=ONBOARD_PERMISSIONS,
    responses={
        **COMMON_ERRORS,
        400: error_examples(ContractDatesException, ContractApproverException),
        409: error_examples(ContractNumberTakenException, ContractorPinflStaffException),
    },
)
async def onboard_contractor(
    data: ContractOnboardDTO, db: DBDep, user: CurrentUserDep, request: Request
):
    result = await ContractOnboardingService(db).onboard(data, user, client_ip(request))
    return ResponseBuilder.success(data=result, message="Contract created.", status_code=201)


@router.get(
    "/{contract_id}/docx",
    summary="Договор в .docx по шаблону Фонда",
    description="Паспортные данные берутся из карточки исполнителя в кадрах (просмотр пишется в журнал).",
    response_class=Response,
    dependencies=[
        Depends(require_permission(Module.CONTRACTS, Action.READ)),
        Depends(require_permission(Module.HR_PII, Action.READ)),
    ],
    responses={
        **DOCX_RESPONSE,
        **READ_ERRORS,
        **NOT_FOUND,
        500: error_examples(HrEncryptionNotConfiguredException),
    },
)
async def get_contract_docx(contract_id: int, db: DBDep, user: CurrentUserDep, request: Request):
    content, name = await ContractOnboardingService(db).docx(contract_id, user, client_ip(request))
    return Response(
        content,
        media_type=DOCX_TYPE,
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}",
            "Cache-Control": "no-store",
        },
    )


@router.get(
    "/{contract_id}",
    summary="Договор",
    dependencies=[Depends(require_permission(Module.CONTRACTS, Action.READ))],
    responses={200: success_example(CONTRACT, "Contract retrieved."), **READ_ERRORS, **NOT_FOUND},
)
async def get_contract(contract_id: int, db: DBDep):
    data = await ContractService(db).get_detail(contract_id)
    return ResponseBuilder.success(data=data, message="Contract retrieved.")


@router.patch(
    "/{contract_id}",
    summary="Изменить договор или закрыть его (status=CLOSED)",
    description=(
        "Пока по договору есть отправленные или подписанные акты, номер, дата, исполнитель "
        "и имена сторон не меняются (409 `contract_in_use`): они вошли в подписанное содержимое."
    ),
    dependencies=[Depends(require_permission(Module.CONTRACTS, Action.UPDATE))],
    responses={
        200: success_example(CONTRACT, "Contract updated."),
        **COMMON_ERRORS,
        400: error_examples(
            ContractDatesException, ContractContractorException, ContractApproverException
        ),
        409: error_examples(ContractNumberTakenException, ContractInUseException),
        **NOT_FOUND,
    },
)
async def update_contract(contract_id: int, data: ContractUpdateDTO, db: DBDep):
    result = await ContractService(db).update(contract_id, data)
    return ResponseBuilder.success(data=result, message="Contract updated.")


@router.delete(
    "/{contract_id}",
    summary="Удалить договор без актов",
    dependencies=[Depends(require_permission(Module.CONTRACTS, Action.DELETE))],
    responses={
        200: success_example(None, "Contract deleted."),
        **COMMON_ERRORS,
        409: error_examples(ContractInUseException),
        **NOT_FOUND,
    },
)
async def delete_contract(contract_id: int, db: DBDep):
    await ContractService(db).delete(contract_id)
    return ResponseBuilder.success(message="Contract deleted.")


@my_router.get(
    "",
    summary="Мои договоры",
    dependencies=[Depends(require_permission(Module.ACTS, Action.READ))],
    responses={200: paginated_example(CONTRACT), **READ_ERRORS},
)
async def get_my_contracts(
    db: DBDep, user: CurrentUserDep, pagination: PaginationDep, filters: FilterDep
):
    data = await ContractService(db).my_list(user, filters, pagination.page, pagination.per_page)
    return ResponseBuilder.success(data=data, message="Contracts retrieved.")
