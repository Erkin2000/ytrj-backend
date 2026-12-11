"""Кадры (admin.yoshlarfondi.uz): отделы, должности, сотрудники, паспорт, файлы, журнал."""

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import FileResponse

from src.common.dependencies import CurrentUserDep, DBDep, PaginationDep, require_permission
from src.common.responses.exceptions import (
    HrDepartmentNotFoundException,
    HrEmployeeFileNotFoundException,
    HrEmployeeNotFoundException,
    HrPositionNotFoundException,
)
from src.common.responses.response import ResponseBuilder
from src.common.swagger.responses import COMMON_ERRORS, error_examples, success_example
from src.hr.enums import EmployeeFileCategory, EmployeeKind, EmployeeStatus
from src.hr.schemas.hr_schema import (
    DepartmentCreateDTO,
    DepartmentUpdateDTO,
    EmployeeCreateDTO,
    EmployeeRoleAssignDTO,
    EmployeeUpdateDTO,
    ImportCommitDTO,
    PassportUpdateDTO,
    PositionCreateDTO,
    PositionUpdateDTO,
)
from src.hr.services.directory_service import HrDirectoryService
from src.hr.services.employee_service import HrEmployeeService
from src.hr.services.import_service import HrImportService
from src.rbac.permissions import Action, Module

router = APIRouter(prefix="/hr", tags=["Кадры (HR)"])

DEPARTMENT_EXAMPLE = {
    "id": 1,
    "name": "Moliya boʻlimi",
    "parent_id": None,
    "head_employee_id": None,
    "sort_order": 0,
    "employee_count": 4,
}
POSITION_EXAMPLE = {"id": 3, "name": "Bosh mutaxassis", "department": {"id": 1, "name": "Moliya"}}
EMPLOYEE_ITEM_EXAMPLE = {
    "id": 10,
    "kind": "STAFF",
    "status": "ACTIVE",
    "full_name": "Aliyev Vali Karimovich",
    "department": {"id": 1, "name": "Moliya boʻlimi"},
    "position": {"id": 3, "name": "Bosh mutaxassis"},
    "phone": "+998901234567",
    "email": "v.aliyev@yoshlarfondi.uz",
    "hire_date": "2025-03-01",
    "has_photo": True,
    "user_id": None,
}
FILE_EXAMPLE = {
    "id": 5,
    "category": "DIPLOMA",
    "title": "Bakalavr diplomi",
    "file_name": "diplom.pdf",
    "content_type": "application/pdf",
    "file_size": 240133,
    "sha256": "9f2c…",
    "uploaded_by": {"id": 1, "full_name": "HR", "username": "hr1"},
    "created_at": "2026-11-28T09:00:00Z",
}
EMPLOYEE_NOT_FOUND = {404: error_examples(HrEmployeeNotFoundException)}
FILE_NOT_FOUND = {404: error_examples(HrEmployeeNotFoundException, HrEmployeeFileNotFoundException)}


def client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def perm(module: Module, action: Action):
    return [Depends(require_permission(module, action))]


# ---------- отделы ----------


@router.get(
    "/departments",
    summary="Отделы (с числом работающих сотрудников)",
    dependencies=perm(Module.HR_SETTINGS, Action.READ),
    responses={
        200: success_example([DEPARTMENT_EXAMPLE], "Departments retrieved."),
        **COMMON_ERRORS,
    },
)
async def list_departments(db: DBDep):
    data = await HrDirectoryService(db).list_departments()
    return ResponseBuilder.success(data=data, message="Departments retrieved.")


@router.post(
    "/departments",
    status_code=201,
    summary="Создать отдел",
    dependencies=perm(Module.HR_SETTINGS, Action.UPDATE),
    responses={201: success_example(DEPARTMENT_EXAMPLE, "Department created."), **COMMON_ERRORS},
)
async def create_department(data: DepartmentCreateDTO, db: DBDep):
    department = await HrDirectoryService(db).create_department(data)
    return ResponseBuilder.success(data=department, message="Department created.", status_code=201)


@router.patch(
    "/departments/{department_id}",
    summary="Изменить отдел",
    dependencies=perm(Module.HR_SETTINGS, Action.UPDATE),
    responses={
        200: success_example(DEPARTMENT_EXAMPLE, "Department updated."),
        **COMMON_ERRORS,
        404: error_examples(HrDepartmentNotFoundException),
    },
)
async def update_department(department_id: int, data: DepartmentUpdateDTO, db: DBDep):
    department = await HrDirectoryService(db).update_department(department_id, data)
    return ResponseBuilder.success(data=department, message="Department updated.")


@router.delete(
    "/departments/{department_id}",
    summary="Удалить отдел без сотрудников, должностей и подотделов",
    dependencies=perm(Module.HR_SETTINGS, Action.UPDATE),
    responses={200: success_example(None, "Department deleted."), **COMMON_ERRORS},
)
async def delete_department(department_id: int, db: DBDep):
    await HrDirectoryService(db).delete_department(department_id)
    return ResponseBuilder.success(message="Department deleted.")


# ---------- должности ----------


@router.get(
    "/positions",
    summary="Должности",
    dependencies=perm(Module.HR_SETTINGS, Action.READ),
    responses={200: success_example([POSITION_EXAMPLE], "Positions retrieved."), **COMMON_ERRORS},
)
async def list_positions(db: DBDep, department_id: int | None = None):
    data = await HrDirectoryService(db).list_positions(department_id)
    return ResponseBuilder.success(data=data, message="Positions retrieved.")


@router.post(
    "/positions",
    status_code=201,
    summary="Создать должность",
    dependencies=perm(Module.HR_SETTINGS, Action.UPDATE),
    responses={201: success_example(POSITION_EXAMPLE, "Position created."), **COMMON_ERRORS},
)
async def create_position(data: PositionCreateDTO, db: DBDep):
    position = await HrDirectoryService(db).create_position(data)
    return ResponseBuilder.success(data=position, message="Position created.", status_code=201)


@router.patch(
    "/positions/{position_id}",
    summary="Изменить должность",
    dependencies=perm(Module.HR_SETTINGS, Action.UPDATE),
    responses={
        200: success_example(POSITION_EXAMPLE, "Position updated."),
        **COMMON_ERRORS,
        404: error_examples(HrPositionNotFoundException),
    },
)
async def update_position(position_id: int, data: PositionUpdateDTO, db: DBDep):
    position = await HrDirectoryService(db).update_position(position_id, data)
    return ResponseBuilder.success(data=position, message="Position updated.")


@router.delete(
    "/positions/{position_id}",
    summary="Удалить должность, не назначенную сотрудникам",
    dependencies=perm(Module.HR_SETTINGS, Action.UPDATE),
    responses={200: success_example(None, "Position deleted."), **COMMON_ERRORS},
)
async def delete_position(position_id: int, db: DBDep):
    await HrDirectoryService(db).delete_position(position_id)
    return ResponseBuilder.success(message="Position deleted.")


# ---------- сотрудники ----------


@router.get(
    "/employees",
    summary="Сотрудники: штат (STAFF) и специалисты ГПД (FHSH)",
    description="Поиск `q` — по Ф.И.О., ПИНФЛ, телефону, email.",
    dependencies=perm(Module.HR_EMPLOYEES, Action.READ),
    responses={
        200: success_example(
            {
                "items": [EMPLOYEE_ITEM_EXAMPLE],
                "pagination": {"page": 1, "per_page": 20, "total": 1, "pages": 1},
            },
            "Employees retrieved.",
        ),
        **COMMON_ERRORS,
    },
)
async def list_employees(
    db: DBDep,
    pagination: PaginationDep,
    kind: EmployeeKind | None = None,
    status: EmployeeStatus | None = None,
    department_id: int | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
):
    data = await HrEmployeeService(db).get_list(
        pagination.page, pagination.per_page, kind, status, department_id, q
    )
    return ResponseBuilder.success(data=data, message="Employees retrieved.")


@router.post(
    "/employees",
    status_code=201,
    summary="Добавить сотрудника",
    dependencies=perm(Module.HR_EMPLOYEES, Action.CREATE),
    responses={201: success_example(EMPLOYEE_ITEM_EXAMPLE, "Employee created."), **COMMON_ERRORS},
)
async def create_employee(
    data: EmployeeCreateDTO, db: DBDep, user: CurrentUserDep, request: Request
):
    employee = await HrEmployeeService(db).create(user, data, client_ip(request))
    return ResponseBuilder.success(data=employee, message="Employee created.", status_code=201)


@router.get(
    "/employees/{employee_id}",
    summary="Карточка сотрудника",
    dependencies=perm(Module.HR_EMPLOYEES, Action.READ),
    responses={
        200: success_example(EMPLOYEE_ITEM_EXAMPLE, "Employee found."),
        **COMMON_ERRORS,
        **EMPLOYEE_NOT_FOUND,
    },
)
async def get_employee(employee_id: int, db: DBDep):
    employee = await HrEmployeeService(db).get_detail(employee_id)
    return ResponseBuilder.success(data=employee, message="Employee found.")


@router.get(
    "/employees/{employee_id}/portfolio",
    summary="Портфолио: карточка, объективка, обязанности, паспорт (маска), файлы",
    description=(
        "`passport` — только с правом `hr_pii.read` (серия и номер замаскированы); "
        "`files` — только с правом `hr_files.read`."
    ),
    dependencies=perm(Module.HR_EMPLOYEES, Action.READ),
    responses={
        200: success_example({"employee": EMPLOYEE_ITEM_EXAMPLE}, "Portfolio retrieved."),
        **COMMON_ERRORS,
        **EMPLOYEE_NOT_FOUND,
    },
)
async def get_portfolio(employee_id: int, db: DBDep, user: CurrentUserDep):
    portfolio = await HrEmployeeService(db).get_portfolio(user, employee_id)
    return ResponseBuilder.success(data=portfolio, message="Portfolio retrieved.")


@router.patch(
    "/employees/{employee_id}",
    summary="Изменить карточку, объективку или обязанности",
    description="Списки (`education`, `experience`, `languages`, `duties`) заменяются целиком.",
    dependencies=perm(Module.HR_EMPLOYEES, Action.UPDATE),
    responses={
        200: success_example(EMPLOYEE_ITEM_EXAMPLE, "Employee updated."),
        **COMMON_ERRORS,
        **EMPLOYEE_NOT_FOUND,
    },
)
async def update_employee(
    employee_id: int, data: EmployeeUpdateDTO, db: DBDep, user: CurrentUserDep, request: Request
):
    employee = await HrEmployeeService(db).update(user, employee_id, data, client_ip(request))
    return ResponseBuilder.success(data=employee, message="Employee updated.")


@router.put(
    "/employees/{employee_id}/role",
    summary="Выдать / отозвать роль сотруднику на платформе",
    description=(
        "Роль выдаётся учётке сотрудника. Если учётка не привязана, она ищется по ПИНФЛ "
        "сотрудника или создаётся (логин `xodim.<ПИНФЛ>`, вход через YIA Portal). "
        "Нужны также права `users.update` (и `users.create` для новой учётки)."
    ),
    dependencies=perm(Module.HR_EMPLOYEES, Action.UPDATE),
    responses={
        200: success_example(EMPLOYEE_ITEM_EXAMPLE, "Role assigned."),
        **COMMON_ERRORS,
        **EMPLOYEE_NOT_FOUND,
    },
)
async def assign_employee_role(
    employee_id: int, data: EmployeeRoleAssignDTO, db: DBDep, user: CurrentUserDep, request: Request
):
    employee = await HrEmployeeService(db).assign_role(
        user, employee_id, data.role_id, client_ip(request), force=data.force
    )
    return ResponseBuilder.success(data=employee, message="Role assigned.")


@router.delete(
    "/employees/{employee_id}",
    summary="Удалить сотрудника вместе с файлами",
    description="Уволенного сотрудника лучше не удалять, а перевести в `status=DISMISSED`.",
    dependencies=perm(Module.HR_EMPLOYEES, Action.DELETE),
    responses={
        200: success_example(None, "Employee deleted."),
        **COMMON_ERRORS,
        **EMPLOYEE_NOT_FOUND,
    },
)
async def delete_employee(employee_id: int, db: DBDep, user: CurrentUserDep, request: Request):
    await HrEmployeeService(db).delete(user, employee_id, client_ip(request))
    return ResponseBuilder.success(message="Employee deleted.")


@router.get(
    "/employees/{employee_id}/audit",
    summary="Журнал: кто смотрел паспорт, скачивал файлы, менял карточку",
    dependencies=perm(Module.HR_PII, Action.READ),
    responses={200: success_example({"items": []}, "Audit log retrieved."), **COMMON_ERRORS},
)
async def employee_audit(employee_id: int, db: DBDep, pagination: PaginationDep):
    data = await HrEmployeeService(db).audit_log(employee_id, pagination.page, pagination.per_page)
    return ResponseBuilder.success(data=data, message="Audit log retrieved.")


# ---------- паспорт ----------


@router.get(
    "/employees/{employee_id}/passport",
    summary="Паспорт полностью (просмотр пишется в журнал)",
    dependencies=perm(Module.HR_PII, Action.READ),
    responses={
        200: success_example(
            {
                "series_number": "AA1234567",
                "issued_by": "Toshkent sh. IIB",
                "issued_on": "2020-05-01",
                "expires_on": "2030-04-30",
            },
            "Passport retrieved.",
        ),
        **COMMON_ERRORS,
        **EMPLOYEE_NOT_FOUND,
    },
)
async def get_passport(employee_id: int, db: DBDep, user: CurrentUserDep, request: Request):
    passport = await HrEmployeeService(db).get_passport(user, employee_id, client_ip(request))
    return ResponseBuilder.success(data=passport, message="Passport retrieved.")


@router.put(
    "/employees/{employee_id}/passport",
    summary="Ввести или заменить паспорт (хранится в зашифрованном виде)",
    dependencies=perm(Module.HR_PII, Action.UPDATE),
    responses={
        200: success_example(
            {"has_passport": True, "series_number_masked": "AA*****67", "expires_on": "2030-04-30"},
            "Passport saved.",
        ),
        **COMMON_ERRORS,
        **EMPLOYEE_NOT_FOUND,
    },
)
async def set_passport(
    employee_id: int, data: PassportUpdateDTO, db: DBDep, user: CurrentUserDep, request: Request
):
    passport = await HrEmployeeService(db).set_passport(user, employee_id, data, client_ip(request))
    return ResponseBuilder.success(data=passport, message="Passport saved.")


# ---------- фото ----------


@router.put(
    "/employees/{employee_id}/photo",
    summary="Фото сотрудника (JPEG / PNG)",
    dependencies=perm(Module.HR_EMPLOYEES, Action.UPDATE),
    responses={200: success_example(EMPLOYEE_ITEM_EXAMPLE, "Photo saved."), **COMMON_ERRORS},
)
async def set_photo(
    employee_id: int,
    db: DBDep,
    user: CurrentUserDep,
    file: UploadFile = File(..., description="JPEG или PNG."),
):
    employee = await HrEmployeeService(db).set_photo(user, employee_id, file)
    return ResponseBuilder.success(data=employee, message="Photo saved.")


@router.get(
    "/employees/{employee_id}/photo",
    summary="Фото сотрудника (файл)",
    dependencies=perm(Module.HR_EMPLOYEES, Action.READ),
    response_class=FileResponse,
    responses={**COMMON_ERRORS, **FILE_NOT_FOUND},
)
async def get_photo(employee_id: int, db: DBDep):
    photo = await HrEmployeeService(db).photo_to_send(employee_id)
    return FileResponse(photo.path, media_type=photo.content_type, filename=photo.file_name)


# ---------- файлы ----------


@router.get(
    "/employees/{employee_id}/files",
    summary="Файлы сотрудника: дипломы, сертификаты, сканы",
    dependencies=perm(Module.HR_FILES, Action.READ),
    responses={200: success_example([FILE_EXAMPLE], "Files retrieved."), **COMMON_ERRORS},
)
async def list_files(employee_id: int, db: DBDep):
    files = await HrEmployeeService(db).list_files(employee_id)
    return ResponseBuilder.success(data=files, message="Files retrieved.")


@router.post(
    "/employees/{employee_id}/files",
    status_code=201,
    summary="Загрузить файл сотрудника",
    description=(
        "PDF, DOCX, XLSX, JPEG, PNG до `HR_FILE_MAX_SIZE_MB`. Проверяется содержимое; документы с "
        "макросами и архивы-бомбы отклоняются. Файл хранится в закрытом каталоге."
    ),
    dependencies=perm(Module.HR_FILES, Action.CREATE),
    responses={201: success_example(FILE_EXAMPLE, "File uploaded."), **COMMON_ERRORS},
)
async def upload_file(
    employee_id: int,
    db: DBDep,
    user: CurrentUserDep,
    request: Request,
    file: UploadFile = File(...),
    category: EmployeeFileCategory = Form(EmployeeFileCategory.OTHER),
    title: str | None = Form(None, max_length=255),
):
    record = await HrEmployeeService(db).upload_file(
        user, employee_id, file, category, title, client_ip(request)
    )
    return ResponseBuilder.success(data=record, message="File uploaded.", status_code=201)


@router.get(
    "/employees/{employee_id}/files/{file_id}",
    summary="Скачать файл сотрудника (пишется в журнал)",
    dependencies=perm(Module.HR_FILES, Action.READ),
    response_class=FileResponse,
    responses={**COMMON_ERRORS, **FILE_NOT_FOUND},
)
async def download_file(
    employee_id: int, file_id: int, db: DBDep, user: CurrentUserDep, request: Request
):
    item = await HrEmployeeService(db).file_to_send(user, employee_id, file_id, client_ip(request))
    return FileResponse(item.path, media_type=item.content_type, filename=item.file_name)


@router.delete(
    "/employees/{employee_id}/files/{file_id}",
    summary="Удалить файл сотрудника",
    dependencies=perm(Module.HR_FILES, Action.DELETE),
    responses={200: success_example(None, "File deleted."), **COMMON_ERRORS, **FILE_NOT_FOUND},
)
async def delete_file(
    employee_id: int, file_id: int, db: DBDep, user: CurrentUserDep, request: Request
):
    await HrEmployeeService(db).delete_file(user, employee_id, file_id, client_ip(request))
    return ResponseBuilder.success(message="File deleted.")


# ---------- импорт из Excel / Word ----------

IMPORT_ROW_EXAMPLE = {
    "row": 3,
    "full_name": "Aliyev Vali Karimovich",
    "kind": "STAFF",
    "pinfl": "30101199012345",
    "phone": "+998901234567",
    "department": "Moliya boʻlimi",
    "position": "Bosh mutaxassis",
    "hire_date": "2025-03-01",
}


@router.post(
    "/import/preview",
    summary="Импорт сотрудников: разбор файла Excel / Word без сохранения",
    description=(
        "XLSX — первый лист с шапкой, DOCX — первая таблица с шапкой. Шапка: столбец Ф.И.О. и ещё "
        "хотя бы один узнаваемый (ПИНФЛ, телефон, отдел, должность, дата приёма…), на узбекском, "
        "русском или английском. Сотрудник ищется по ПИНФЛ: `action` = create / update / skip."
    ),
    dependencies=perm(Module.HR_EMPLOYEES, Action.CREATE),
    responses={
        200: success_example(
            {
                "source": "xlsx",
                "sheet": "Xodimlar",
                "columns": {"full_name": "F.I.Sh.", "pinfl": "JShShIR"},
                "ignored_columns": ["№"],
                "rows": [{**IMPORT_ROW_EXAMPLE, "action": "create", "errors": [], "warnings": []}],
                "new_departments": ["Moliya boʻlimi"],
                "new_positions": [],
            },
            "Import preview ready.",
        ),
        **COMMON_ERRORS,
    },
)
async def import_preview(db: DBDep, user: CurrentUserDep, file: UploadFile = File(...)):
    preview = await HrImportService(db).preview(user, file)
    return ResponseBuilder.success(data=preview, message="Import preview ready.")


@router.post(
    "/import/commit",
    summary="Импорт сотрудников: загрузить выбранные строки",
    description=(
        "Строки из предпросмотра (можно исправить и убрать лишние). Загружаются одной транзакцией; "
        "строки с ошибками пропускаются и возвращаются в `skipped`. При обновлении пустые ячейки "
        "не стирают данные сотрудника."
    ),
    dependencies=perm(Module.HR_EMPLOYEES, Action.CREATE),
    responses={
        200: success_example(
            {
                "created": 12,
                "updated": 3,
                "skipped": [{"row": 7, "errors": ["Full name is empty"]}],
                "created_departments": ["Moliya boʻlimi"],
                "created_positions": [],
            },
            "Employees imported.",
        ),
        **COMMON_ERRORS,
    },
)
async def import_commit(data: ImportCommitDTO, db: DBDep, user: CurrentUserDep, request: Request):
    result = await HrImportService(db).commit(user, data, client_ip(request))
    return ResponseBuilder.success(data=result, message="Employees imported.")
