"""Бухгалтерия: выписки казначейства по лицевым счетам Фонда и годовой дашборд."""

from typing import Annotated

from fastapi import APIRouter, Depends, File, Query, UploadFile

from src.common.dependencies import CurrentUserDep, DBDep, PaginationDep, require_permission
from src.common.responses.exceptions import (
    TreasuryAccountNotFoundException,
    TreasuryStatementNotFoundException,
    TreasuryUploadException,
)
from src.common.responses.response import ResponseBuilder
from src.common.swagger.responses import (
    COMMON_ERRORS,
    error_examples,
    paginated_example,
    success_example,
)
from src.rbac.permissions import Action, Module
from src.treasury.schemas.treasury_schema import (
    TreasuryAccountUpdateDTO,
    TreasuryTransactionFilterDTO,
)
from src.treasury.services.treasury_service import TreasuryService

router = APIRouter(prefix="/accounting/treasury", tags=["Бухгалтерия: казначейские счета"])

read_dep = Depends(require_permission(Module.TREASURY, Action.READ))
create_dep = Depends(require_permission(Module.TREASURY, Action.CREATE))
update_dep = Depends(require_permission(Module.TREASURY, Action.UPDATE))
delete_dep = Depends(require_permission(Module.TREASURY, Action.DELETE))

STATEMENT_EXAMPLE = {
    "id": 4,
    "account_number": "307910860262777047908225004",
    "account_name": "100 mln so'mgacha imtiyozli kredit",
    "currency": "UZS",
    "period_from": "2025-01-01",
    "period_to": "2025-12-31",
    "file_name": "307910860262777047908225004_100_mln_so'mgacha_imtiyozli_kredit.xlsm",
    "rows_count": 170,
    "uploaded_by": {"id": 1, "full_name": "Super Admin", "username": "admin"},
    "created_at": "2026-12-06T10:00:00Z",
}
TRANSACTION_EXAMPLE = {
    "id": 101,
    "external_id": 1223354352,
    "account_number": "307910860262777047908225004",
    "account_name": "100 mln so'mgacha imtiyozli kredit",
    "currency": "UZS",
    "date": "2025-12-26",
    "kind": "payment",
    "direction": "out",
    "amount": 2280000000.0,
    "category": "credit_to_bank",
    "budget_code": "4821190",
    "counterparty": "O`ZBEKISTON RESPUBLIKASI AKSIYADORLIK TIJORAT XALQ BANKI",
    "bank": "Xalq banki",
    "doc_no": "4997",
    "details": "Предоплата 100% за Услуги по возмещению финансовых расходов…",
}
NOT_FOUND = {404: error_examples(TreasuryStatementNotFoundException)}


@router.get(
    "/years",
    summary="Годы, за которые загружены операции",
    dependencies=[read_dep],
    responses={200: success_example([2025], "Years retrieved."), **COMMON_ERRORS},
)
async def get_years(db: DBDep):
    return ResponseBuilder.success(
        data=await TreasuryService(db).years(), message="Years retrieved."
    )


@router.post(
    "/statements",
    summary="Загрузить выписки казначейства (.xlsx / .xlsm)",
    description=(
        "Выгрузки «Информация о движении средств по лицевым счетам», по одной на счёт, до 30 файлов "
        "по 10 МБ. Повторная загрузка счёта заменяет операции с теми же ID казначейства. Файлы, "
        "которые не удалось прочитать, возвращаются в `failed` с кодом: `not_treasury_statement`, "
        "`empty`, `too_large`, `bad_file`."
    ),
    dependencies=[create_dep],
    responses={
        200: success_example(
            {
                "uploaded": [
                    {
                        "file_name": STATEMENT_EXAMPLE["file_name"],
                        "account_number": STATEMENT_EXAMPLE["account_number"],
                        "account_name": STATEMENT_EXAMPLE["account_name"],
                        "currency": "UZS",
                        "period_from": "2025-01-01",
                        "period_to": "2025-12-31",
                        "rows": 170,
                        "replaced": 0,
                    }
                ],
                "failed": [{"file_name": "notes.xlsx", "error": "not_treasury_statement"}],
            },
            "Statements uploaded.",
        ),
        400: error_examples(TreasuryUploadException),
        **COMMON_ERRORS,
    },
)
async def upload_statements(db: DBDep, user: CurrentUserDep, files: list[UploadFile] = File(...)):
    data = await TreasuryService(db).upload(user, files)
    return ResponseBuilder.success(data=data, message="Statements uploaded.")


@router.get(
    "/statements",
    summary="Загруженные выписки",
    dependencies=[read_dep],
    responses={200: success_example([STATEMENT_EXAMPLE], "Statements retrieved."), **COMMON_ERRORS},
)
async def get_statements(db: DBDep):
    data = await TreasuryService(db).statements()
    return ResponseBuilder.success(data=data, message="Statements retrieved.")


@router.delete(
    "/statements/{statement_id}",
    summary="Удалить выписку вместе с её операциями",
    dependencies=[delete_dep],
    responses={200: success_example(None, "Statement deleted."), **COMMON_ERRORS, **NOT_FOUND},
)
async def delete_statement(statement_id: int, db: DBDep):
    await TreasuryService(db).delete_statement(statement_id)
    return ResponseBuilder.success(message="Statement deleted.")


@router.patch(
    "/accounts/{account_number}",
    summary="Переименовать счёт",
    description="Название счёта на дашборде; при первой загрузке берётся из имени файла.",
    dependencies=[update_dep],
    responses={
        200: success_example(
            {
                "account_number": STATEMENT_EXAMPLE["account_number"],
                "name": "Kredit ≤100 mln",
                "currency": "UZS",
            },
            "Account updated.",
        ),
        404: error_examples(TreasuryAccountNotFoundException),
        **COMMON_ERRORS,
    },
)
async def rename_account(account_number: str, data: TreasuryAccountUpdateDTO, db: DBDep):
    account = await TreasuryService(db).rename_account(account_number, data.name.strip())
    return ResponseBuilder.success(data=account, message="Account updated.")


@router.get(
    "/dashboard",
    summary="Годовой дашборд по всем счетам",
    description=(
        "Показатели, помесячное размещение по программам, ресурсы по банкам, депозиты, "
        "содержание аппарата, валютный счёт и замечания бухгалтера (`findings`). Суммы — в валюте "
        "счёта: сумы, по валютному счёту — доллары."
    ),
    dependencies=[read_dep],
    responses={
        200: success_example(
            {"year": 2025, "kpis": {"deployed": 258957246433.33}}, "Dashboard ready."
        ),
        **COMMON_ERRORS,
    },
)
async def get_dashboard(db: DBDep, year: Annotated[int, Query(ge=2000, le=2100)]):
    data = await TreasuryService(db).dashboard(year)
    return ResponseBuilder.success(data=data, message="Dashboard ready.")


@router.get(
    "/transactions",
    summary="Операции по счетам",
    description="Фильтры: `year`, `account`, `category`, `direction`, `search` (контрагент, назначение, № документа).",
    dependencies=[read_dep],
    responses={
        200: paginated_example(TRANSACTION_EXAMPLE, "Transactions retrieved."),
        **COMMON_ERRORS,
    },
)
async def get_transactions(
    db: DBDep,
    pagination: PaginationDep,
    filters: Annotated[TreasuryTransactionFilterDTO, Depends()],
):
    data = await TreasuryService(db).transactions(filters, pagination.page, pagination.per_page)
    return ResponseBuilder.success(data=data, message="Transactions retrieved.")
