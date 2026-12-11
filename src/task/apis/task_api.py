"""Задачи, ежедневные отчёты, KPI и уведомления.

Своё (свои задачи, отчёт, уведомления, оценка задач, где вы проверяющий) — без особых прав;
tasks.* — то же над чужими: постановка (create), просмотр всех и KPI (read), изменение (update),
удаление (delete), оценка любых задач и отчётов (approve).
"""

from datetime import date
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import Response

from src.common.dependencies import CurrentUserDep, DBDep, PaginationDep
from src.common.responses.exceptions import (
    DailyReportDateException,
    DailyReportNotFoundException,
    DailyReportTaskException,
    NotificationNotFoundException,
    TaskAccessDeniedException,
    TaskAssigneeException,
    TaskAttachmentNotFoundException,
    TaskChecklistItemNotFoundException,
    TaskNotFoundException,
    TaskProjectNotFoundException,
    TaskTransitionException,
)
from src.common.responses.response import ResponseBuilder
from src.common.swagger.responses import (
    COMMON_ERRORS,
    error_examples,
    paginated_example,
    success_example,
)
from src.task import config
from src.task.schemas.settings_schema import TaskSettingsDTO
from src.task.schemas.summary_schema import DailySummaryFilterDTO, TaskReturnsFilterDTO
from src.task.schemas.task_schema import (
    ChecklistItemCreateDTO,
    ChecklistItemUpdateDTO,
    DailyReportFilterDTO,
    DailyReportReviewDTO,
    DailyReportSaveDTO,
    MyReportsFilterDTO,
    NotificationFilterDTO,
    TaskAcceptDTO,
    TaskBoardFilterDTO,
    TaskCommentCreateDTO,
    TaskCreateDTO,
    TaskDashboardFilterDTO,
    TaskDelegateDTO,
    TaskFilterDTO,
    TaskMoveDTO,
    TaskPeopleFilterDTO,
    TaskProgressDTO,
    TaskProjectCreateDTO,
    TaskProjectUpdateDTO,
    TaskRejectDTO,
    TaskReturnDTO,
    TaskReviewDTO,
    TaskSubmitDTO,
    TaskUpdateDTO,
)
from src.task.services.kpi_service import TaskKpiService
from src.task.services.notification_service import NotificationService
from src.task.services.project_service import TaskProjectService
from src.task.services.report_service import DailyReportService
from src.task.services.settings_service import TaskSettingsService
from src.task.services.summary_service import TaskSummaryService
from src.task.services.task_service import TaskService

ACTOR = {"id": 7, "full_name": "Karimov Aziz", "username": "a.karimov"}
TASK_ITEM = {
    "id": 12,
    "title": "Choraklik hisobotni tayyorlash",
    "status": "IN_PROGRESS",
    "priority": "HIGH",
    "creator": ACTOR,
    "assignee": {"id": 9, "full_name": "Rahimova Dilnoza", "username": "d.rahimova"},
    "reviewer": ACTOR,
    "project": {"id": 2, "name": "Hisobotlar", "color": "blue"},
    "department": {"id": 4, "name": "Moliya boʻlimi"},
    "labels": ["moliya"],
    "start_date": "2026-12-07",
    "due_date": "2026-12-12",
    "due_time": "17:00:00",
    "overdue": False,
    "progress": 40,
    "position": -3.0,
    "score": None,
    "on_time": None,
    "rework_count": 0,
    "fail_count": 0,
    "review_outcome": None,
    "return_source": None,
    "returned_on_behalf": False,
    "checklist_total": 3,
    "checklist_done": 1,
    "attachments_count": 1,
    "completed_at": None,
    "created_at": "2026-12-07T05:00:00Z",
    "updated_at": "2026-12-07T09:00:00Z",
}
TASK = {
    **TASK_ITEM,
    "description": "1-chorak boʻyicha moliyaviy hisobot",
    "checklist": [{"id": 1, "text": "Maʼlumot yigʻish", "done": True, "position": 0}],
    "attachments": [],
    "started_at": "2026-12-07T06:00:00Z",
    "submitted_at": None,
    "result_note": None,
    "review_comment": None,
    "reviewed_by": None,
    "reviewed_at": None,
    "score_penalty": None,
    "next_penalty": 0,
    "can": {
        "edit": False,
        "delete": False,
        "start": False,
        "progress": True,
        "submit": True,
        "review": False,
        "cancel": False,
        "reopen": False,
        "comment": True,
        "attach": True,
        "checklist": True,
        "delegate": False,
        "reject": False,
        "reject_on_behalf": False,
    },
}
REPORT = {
    "id": 5,
    "user": ACTOR,
    "report_date": "2026-12-07",
    "done_text": "Hisobot uchun maʼlumot yigʻildi",
    "plan_text": "Jadvalni toʻldirish",
    "blockers": None,
    "hours": "8.0",
    "items": [
        {
            "id": 1,
            "task_id": 12,
            "task_title": "Choraklik hisobotni tayyorlash",
            "progress": 40,
            "note": None,
            "submitted": False,
        }
    ],
    "late": False,
    "reviewer_comment": None,
    "rating": None,
    "rated_by": None,
    "rated_at": None,
    "created_at": "2026-12-07T12:00:00Z",
    "updated_at": "2026-12-07T12:00:00Z",
}
NOTIFICATION = {
    "id": 40,
    "type": "TASK_ASSIGNED",
    "params": {"task_id": 12, "title": "Choraklik hisobotni tayyorlash", "by": "Karimov Aziz"},
    "link": "/tasks?task=12",
    "read": False,
    "created_at": "2026-12-07T05:00:00Z",
}

TASK_NOT_FOUND = {404: error_examples(TaskNotFoundException)}
TASK_ERRORS = {
    **COMMON_ERRORS,
    **TASK_NOT_FOUND,
    400: error_examples(TaskTransitionException),
}
TASK_DONE = {200: success_example(TASK, "Task updated."), **TASK_ERRORS}


async def load_task_settings(db: DBDep) -> None:
    """Перед каждым запросом — свежие настройки задач (их меняют из другого процесса)."""
    await config.load(db.session)


SETTINGS_DEP = [Depends(load_task_settings)]
router = APIRouter(prefix="/tasks", tags=["Задачи"], dependencies=SETTINGS_DEP)
reports_router = APIRouter(
    prefix="/daily-reports", tags=["Задачи: ежедневные отчёты"], dependencies=SETTINGS_DEP
)
notifications_router = APIRouter(
    prefix="/notifications", tags=["Уведомления"], dependencies=SETTINGS_DEP
)

FilterDep = Annotated[TaskFilterDTO, Depends()]


# ---------- настройки ----------


@router.get(
    "/settings",
    summary="Настройки задач",
    description="Календарь, напоминания, правила задач и отчётов, веса KPI, доска, уведомления.",
    responses={
        200: success_example(TaskSettingsDTO().model_dump(mode="json"), "Settings."),
        **COMMON_ERRORS,
    },
)
async def get_settings(db: DBDep, user: CurrentUserDep):
    data = await TaskSettingsService(db).get(user)
    return ResponseBuilder.success(data=data, message="Settings retrieved.")


@router.put(
    "/settings",
    summary="Изменить настройки задач (нужно task_settings.update)",
    description="Заменяет настройки целиком; не переданные разделы — значения по умолчанию.",
    responses={
        200: success_example(TaskSettingsDTO().model_dump(mode="json"), "Settings."),
        **COMMON_ERRORS,
    },
)
async def update_settings(data: TaskSettingsDTO, db: DBDep, user: CurrentUserDep):
    result = await TaskSettingsService(db).update(user, data)
    return ResponseBuilder.success(data=result, message="Settings updated.")


@router.delete(
    "/settings",
    summary="Сбросить настройки задач по умолчанию (нужно task_settings.update)",
    responses={
        200: success_example(TaskSettingsDTO().model_dump(mode="json"), "Settings."),
        **COMMON_ERRORS,
    },
)
async def reset_settings(db: DBDep, user: CurrentUserDep):
    result = await TaskSettingsService(db).reset(user)
    return ResponseBuilder.success(data=result, message="Settings reset.")


# ---------- справочники ----------


@router.get(
    "/departments",
    summary="Отделы для задачи отделу: глава и число сотрудников",
    description=(
        "Отделы из кадров. Задачу отделу получает его глава (`head`); без главы с учётной "
        "записью задачу отделу дать нельзя."
    ),
    responses={**COMMON_ERRORS},
)
async def get_departments(db: DBDep, user: CurrentUserDep):
    data = await TaskService(db).departments(user)
    return ResponseBuilder.success(data=data, message="Departments retrieved.")


@router.get(
    "/people",
    summary="Кого можно назначить исполнителем или проверяющим",
    description="Активные сотрудники с активной карточкой в кадрах (тестовые учётки без карточки не попадают), по отделам; до 300.",
    responses={**COMMON_ERRORS},
)
async def get_people(
    db: DBDep, user: CurrentUserDep, filters: Annotated[TaskPeopleFilterDTO, Depends()]
):
    data = await TaskService(db).people(user, filters)
    return ResponseBuilder.success(data=data, message="People retrieved.")


@router.get(
    "/projects",
    summary="Проекты задач",
    responses={**COMMON_ERRORS},
)
async def get_projects(db: DBDep, user: CurrentUserDep, archived: bool = False):
    data = await TaskProjectService(db).get_list(user, archived)
    return ResponseBuilder.success(data=data, message="Projects retrieved.")


@router.post(
    "/projects",
    status_code=201,
    summary="Новый проект (нужно tasks.create)",
    responses={**COMMON_ERRORS},
)
async def create_project(data: TaskProjectCreateDTO, db: DBDep, user: CurrentUserDep):
    result = await TaskProjectService(db).create(user, data)
    return ResponseBuilder.success(data=result, message="Project created.", status_code=201)


@router.patch(
    "/projects/{project_id}",
    summary="Изменить или архивировать проект (нужно tasks.create)",
    responses={**COMMON_ERRORS, 404: error_examples(TaskProjectNotFoundException)},
)
async def update_project(
    project_id: int, data: TaskProjectUpdateDTO, db: DBDep, user: CurrentUserDep
):
    result = await TaskProjectService(db).update(user, project_id, data)
    return ResponseBuilder.success(data=result, message="Project updated.")


@router.get(
    "/dashboard",
    summary="KPI: задачи, оценки, сроки и дисциплина отчётов за период",
    description=(
        "Всё — с tasks.read; свой KPI (`user_id` = вы) — без прав. KPI = 60% средняя оценка "
        "+ 20% доля в срок + 20% дисциплина отчётов (части, которых нет, не учитываются)."
    ),
    responses={**COMMON_ERRORS},
)
async def get_dashboard(
    db: DBDep, user: CurrentUserDep, filters: Annotated[TaskDashboardFilterDTO, Depends()]
):
    data = await TaskKpiService(db).dashboard(user, filters)
    return ResponseBuilder.success(data=data, message="Dashboard retrieved.")


@router.get(
    "/returns",
    summary="Rad etilganlar: возвраты и отказы по задачам",
    description=(
        "Каждый возврат с проверки — «Rahbar qaytardi» (руководитель или от его имени), "
        "возврат проверяющего и «Bajarilmadi» — с причиной, кто и когда. С tasks.read — все; "
        "иначе — по вашим задачам, задачам ваших отделов и возвраты, сделанные вами."
    ),
    responses={**COMMON_ERRORS},
)
async def get_returns(
    db: DBDep,
    user: CurrentUserDep,
    pagination: PaginationDep,
    filters: Annotated[TaskReturnsFilterDTO, Depends()],
):
    data = await TaskSummaryService(db).returns(user, filters, pagination.page, pagination.per_page)
    return ResponseBuilder.success(data=data, message="Returns retrieved.")


@router.get(
    "/daily-summary",
    summary="Kunlik hisobot: сводка за день по отделам и сотрудникам (для печати)",
    description=(
        "Нужно tasks.read или tasks.approve. По каждому сотруднику: новые задачи, сданные, "
        "принятые с оценкой, возвращённые с причиной, просроченные и ежедневный отчёт."
    ),
    responses={**COMMON_ERRORS},
)
async def get_daily_summary(
    db: DBDep, user: CurrentUserDep, filters: Annotated[DailySummaryFilterDTO, Depends()]
):
    data = await TaskSummaryService(db).daily_summary(user, filters)
    return ResponseBuilder.success(data=data, message="Daily summary retrieved.")


# ---------- задачи ----------


@router.get(
    "",
    summary="Задачи: свои, назначенные мне, поставленные мной, на проверку или все",
    description="Открытые выше, затем по сроку.",
    responses={200: paginated_example(TASK_ITEM, "Tasks retrieved."), **COMMON_ERRORS},
)
async def get_tasks(
    db: DBDep,
    user: CurrentUserDep,
    pagination: PaginationDep,
    filters: FilterDep,
):
    data = await TaskService(db).get_page(user, filters, pagination.page, pagination.per_page)
    return ResponseBuilder.success(data=data, message="Tasks retrieved.")


@router.get(
    "/board",
    summary="Доска: задачи по колонкам статусов",
    description="TODO, IN_PROGRESS, REVIEW и DONE за последние 30 дней; отменённые не показываются.",
    responses={**COMMON_ERRORS},
)
async def get_board(
    db: DBDep, user: CurrentUserDep, filters: Annotated[TaskBoardFilterDTO, Depends()]
):
    data = await TaskService(db).board(user, filters)
    return ResponseBuilder.success(data=data, message="Board retrieved.")


@router.post(
    "",
    status_code=201,
    summary="Новая задача: себе или другому (нужно tasks.create)",
    responses={
        201: success_example(TASK, "Task created."),
        **COMMON_ERRORS,
        400: error_examples(TaskAssigneeException),
    },
)
async def create_task(data: TaskCreateDTO, db: DBDep, user: CurrentUserDep):
    result = await TaskService(db).create(user, data)
    return ResponseBuilder.success(data=result, message="Task created.", status_code=201)


@router.get(
    "/{task_id}",
    summary="Задача",
    description="`can` — какие действия доступны вам.",
    responses={200: success_example(TASK, "Task retrieved."), **COMMON_ERRORS, **TASK_NOT_FOUND},
)
async def get_task(task_id: int, db: DBDep, user: CurrentUserDep):
    data = await TaskService(db).get_detail(user, task_id)
    return ResponseBuilder.success(data=data, message="Task retrieved.")


@router.patch(
    "/{task_id}",
    summary="Изменить задачу (постановщик или tasks.update)",
    responses=TASK_DONE,
)
async def update_task(task_id: int, data: TaskUpdateDTO, db: DBDep, user: CurrentUserDep):
    result = await TaskService(db).update(user, task_id, data)
    return ResponseBuilder.success(data=result, message="Task updated.")


@router.delete(
    "/{task_id}",
    summary="Удалить задачу (tasks.delete; постановщик — пока задача не начата)",
    responses={**COMMON_ERRORS, **TASK_NOT_FOUND},
)
async def delete_task(task_id: int, db: DBDep, user: CurrentUserDep):
    await TaskService(db).delete(user, task_id)
    return ResponseBuilder.success(message="Task deleted.")


@router.post("/{task_id}/start", summary="Взять в работу", responses=TASK_DONE)
async def start_task(task_id: int, db: DBDep, user: CurrentUserDep):
    result = await TaskService(db).start(user, task_id)
    return ResponseBuilder.success(data=result, message="Task updated.")


@router.put("/{task_id}/progress", summary="Прогресс исполнителя, %", responses=TASK_DONE)
async def set_progress(task_id: int, data: TaskProgressDTO, db: DBDep, user: CurrentUserDep):
    result = await TaskService(db).set_progress(user, task_id, data)
    return ResponseBuilder.success(data=result, message="Task updated.")


@router.post(
    "/{task_id}/submit",
    summary="Сдать на проверку",
    description="Проверяющий получит уведомление.",
    responses=TASK_DONE,
)
async def submit_task(task_id: int, data: TaskSubmitDTO, db: DBDep, user: CurrentUserDep):
    result = await TaskService(db).submit(user, task_id, data)
    return ResponseBuilder.success(data=result, message="Task updated.")


@router.post(
    "/{task_id}/delegate",
    summary="Передать задачу отдела сотруднику отдела (глава отдела)",
    description=(
        "Глава отдела задачи, её постановщик или tasks.update. Новый исполнитель — "
        "сотрудник этого отдела (с подотделами); глава продолжает видеть задачу."
    ),
    responses=TASK_DONE,
)
async def delegate_task(task_id: int, data: TaskDelegateDTO, db: DBDep, user: CurrentUserDep):
    result = await TaskService(db).delegate(user, task_id, data)
    return ResponseBuilder.success(data=result, message="Task updated.")


@router.post(
    "/{task_id}/review",
    summary="Итог проверки: Yaxshi bajarildi / Rahbar qaytardi / Bajarilmadi",
    description=(
        "Проверяющий или tasks.approve; исполнитель не может проверить свою задачу. "
        "GOOD — принять с оценкой (минус баллы за прошлые возвраты и «не выполнено» "
        "по настройкам). RETURNED и NOT_DONE возвращают задачу в работу, причина обязательна."
    ),
    responses=TASK_DONE,
)
async def review_task(task_id: int, data: TaskReviewDTO, db: DBDep, user: CurrentUserDep):
    result = await TaskService(db).review(user, task_id, data)
    return ResponseBuilder.success(data=result, message="Task updated.")


@router.post(
    "/{task_id}/reject",
    summary="Rad etish: вернуть с проверки исполнителю с причиной (нужно tasks.reject)",
    description=(
        "Только задача на проверке; исполнитель не может отказать себе. Руководитель (из "
        "настроек задач) — «Rahbar qaytardi»; проверяющий — от своего имени или с "
        "`on_behalf_of_head` от имени руководителя. Задача получает статус RETURNED, "
        "исполнитель дорабатывает и сдаёт снова; возврат снижает итоговую оценку."
    ),
    responses=TASK_DONE,
)
async def reject_task(task_id: int, data: TaskRejectDTO, db: DBDep, user: CurrentUserDep):
    result = await TaskService(db).reject(user, task_id, data)
    return ResponseBuilder.success(data=result, message="Task updated.")


@router.post(
    "/{task_id}/accept",
    summary="Принять с оценкой 0–100% (проверяющий или tasks.approve)",
    description="Исполнитель не может оценить свою задачу. «В срок» — сдано не позже срока.",
    responses=TASK_DONE,
)
async def accept_task(task_id: int, data: TaskAcceptDTO, db: DBDep, user: CurrentUserDep):
    result = await TaskService(db).accept(user, task_id, data)
    return ResponseBuilder.success(data=result, message="Task updated.")


@router.post(
    "/{task_id}/return",
    summary="Вернуть на доработку (проверяющий или tasks.approve)",
    responses=TASK_DONE,
)
async def return_task(task_id: int, data: TaskReturnDTO, db: DBDep, user: CurrentUserDep):
    result = await TaskService(db).return_for_rework(user, task_id, data)
    return ResponseBuilder.success(data=result, message="Task updated.")


@router.post("/{task_id}/cancel", summary="Отменить задачу", responses=TASK_DONE)
async def cancel_task(task_id: int, db: DBDep, user: CurrentUserDep):
    result = await TaskService(db).cancel(user, task_id)
    return ResponseBuilder.success(data=result, message="Task updated.")


@router.post(
    "/{task_id}/reopen",
    summary="Вернуть завершённую или отменённую задачу в работу",
    description="Оценка сбрасывается.",
    responses=TASK_DONE,
)
async def reopen_task(task_id: int, db: DBDep, user: CurrentUserDep):
    result = await TaskService(db).reopen(user, task_id)
    return ResponseBuilder.success(data=result, message="Task updated.")


@router.patch(
    "/{task_id}/move",
    summary="Перетаскивание на доске: колонка и порядок",
    responses={**TASK_DONE, 403: error_examples(TaskAccessDeniedException)},
)
async def move_task(task_id: int, data: TaskMoveDTO, db: DBDep, user: CurrentUserDep):
    result = await TaskService(db).move(user, task_id, data)
    return ResponseBuilder.success(data=result, message="Task updated.")


@router.post("/{task_id}/checklist", summary="Пункт чек-листа", responses=TASK_DONE)
async def add_checklist_item(
    task_id: int, data: ChecklistItemCreateDTO, db: DBDep, user: CurrentUserDep
):
    result = await TaskService(db).add_checklist_item(user, task_id, data)
    return ResponseBuilder.success(data=result, message="Task updated.")


@router.patch(
    "/{task_id}/checklist/{item_id}",
    summary="Изменить или отметить пункт чек-листа",
    responses={**TASK_DONE, 404: error_examples(TaskChecklistItemNotFoundException)},
)
async def update_checklist_item(
    task_id: int, item_id: int, data: ChecklistItemUpdateDTO, db: DBDep, user: CurrentUserDep
):
    result = await TaskService(db).update_checklist_item(user, task_id, item_id, data)
    return ResponseBuilder.success(data=result, message="Task updated.")


@router.delete(
    "/{task_id}/checklist/{item_id}",
    summary="Удалить пункт чек-листа",
    responses={**TASK_DONE, 404: error_examples(TaskChecklistItemNotFoundException)},
)
async def delete_checklist_item(task_id: int, item_id: int, db: DBDep, user: CurrentUserDep):
    result = await TaskService(db).delete_checklist_item(user, task_id, item_id)
    return ResponseBuilder.success(data=result, message="Task updated.")


@router.get("/{task_id}/comments", summary="Комментарии", responses=TASK_ERRORS)
async def get_comments(task_id: int, db: DBDep, user: CurrentUserDep):
    data = await TaskService(db).comments(user, task_id)
    return ResponseBuilder.success(data=data, message="Comments retrieved.")


@router.post(
    "/{task_id}/comments",
    status_code=201,
    summary="Написать комментарий",
    description="Остальные участники получат уведомление.",
    responses=TASK_ERRORS,
)
async def add_comment(task_id: int, data: TaskCommentCreateDTO, db: DBDep, user: CurrentUserDep):
    result = await TaskService(db).add_comment(user, task_id, data)
    return ResponseBuilder.success(data=result, message="Comment added.", status_code=201)


@router.get("/{task_id}/events", summary="Журнал задачи", responses=TASK_ERRORS)
async def get_events(task_id: int, db: DBDep, user: CurrentUserDep):
    data = await TaskService(db).events(user, task_id)
    return ResponseBuilder.success(data=data, message="Events retrieved.")


@router.post(
    "/{task_id}/attachments",
    summary="Прикрепить файл",
    description="PDF, DOCX, XLSX, JPEG, PNG до `HR_FILE_MAX_SIZE_MB`; содержимое проверяется.",
    responses=TASK_DONE,
)
async def upload_attachment(
    task_id: int, db: DBDep, user: CurrentUserDep, file: UploadFile = File(...)
):
    result = await TaskService(db).upload(user, task_id, file)
    return ResponseBuilder.success(data=result, message="Task updated.")


@router.get(
    "/{task_id}/attachments/{attachment_id}",
    summary="Скачать файл задачи",
    response_class=Response,
    responses={**COMMON_ERRORS, 404: error_examples(TaskAttachmentNotFoundException)},
)
async def download_attachment(task_id: int, attachment_id: int, db: DBDep, user: CurrentUserDep):
    content, content_type, name = await TaskService(db).download(user, task_id, attachment_id)
    return Response(
        content,
        media_type=content_type,
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}",
            "Cache-Control": "no-store",
        },
    )


@router.delete(
    "/{task_id}/attachments/{attachment_id}",
    summary="Удалить файл задачи (загрузивший или tasks.update)",
    responses={**TASK_DONE, 404: error_examples(TaskAttachmentNotFoundException)},
)
async def delete_attachment(task_id: int, attachment_id: int, db: DBDep, user: CurrentUserDep):
    result = await TaskService(db).delete_attachment(user, task_id, attachment_id)
    return ResponseBuilder.success(data=result, message="Task updated.")


# ---------- ежедневные отчёты ----------


@reports_router.get(
    "/me",
    summary="Мой календарь отчётов",
    description="По дням: есть ли отчёт и его оценка. По умолчанию — последние 30 дней.",
    responses={**COMMON_ERRORS},
)
async def get_my_days(
    db: DBDep, user: CurrentUserDep, filters: Annotated[MyReportsFilterDTO, Depends()]
):
    data = await DailyReportService(db).my_days(user, filters)
    return ResponseBuilder.success(data=data, message="Reports retrieved.")


@reports_router.get(
    "/me/{report_date}",
    summary="Мой отчёт за день и мои открытые задачи для него",
    responses={**COMMON_ERRORS},
)
async def get_my_report(report_date: date, db: DBDep, user: CurrentUserDep):
    data = await DailyReportService(db).get_mine(user, report_date)
    return ResponseBuilder.success(data=data, message="Report retrieved.")


@reports_router.put(
    "/me/{report_date}",
    summary="Написать или исправить свой отчёт",
    description=(
        "За сегодня или 3 прошедших рабочих дня. Прогресс по задачам из `items` сохраняется в "
        "задачах; `submit` сдаёт задачу на проверку."
    ),
    responses={
        **COMMON_ERRORS,
        400: error_examples(DailyReportDateException, DailyReportTaskException),
    },
)
async def save_my_report(
    report_date: date, data: DailyReportSaveDTO, db: DBDep, user: CurrentUserDep
):
    result = await DailyReportService(db).save_mine(user, report_date, data)
    return ResponseBuilder.success(data=result, message="Report saved.")


@reports_router.get(
    "/missing",
    summary="Кто не написал отчёт за день (нужно tasks.read)",
    description="Обязаны писать сотрудники с активной карточкой в кадрах; в выходной — пусто.",
    responses={**COMMON_ERRORS},
)
async def get_missing(
    db: DBDep,
    user: CurrentUserDep,
    report_date: date,
    department_id: int | None = None,
):
    data = await DailyReportService(db).missing(user, report_date, department_id)
    return ResponseBuilder.success(data=data, message="Missing reports retrieved.")


@reports_router.get(
    "",
    summary="Отчёты сотрудников (нужно tasks.read)",
    responses={200: paginated_example(REPORT, "Reports retrieved."), **COMMON_ERRORS},
)
async def get_reports(
    db: DBDep,
    user: CurrentUserDep,
    pagination: PaginationDep,
    filters: Annotated[DailyReportFilterDTO, Depends()],
):
    data = await DailyReportService(db).get_page(
        user, filters, pagination.page, pagination.per_page
    )
    return ResponseBuilder.success(data=data, message="Reports retrieved.")


@reports_router.get(
    "/{report_id}",
    summary="Отчёт",
    responses={
        200: success_example(REPORT, "Report retrieved."),
        **COMMON_ERRORS,
        404: error_examples(DailyReportNotFoundException),
    },
)
async def get_report(report_id: int, db: DBDep, user: CurrentUserDep):
    data = await DailyReportService(db).get_one(user, report_id)
    return ResponseBuilder.success(data=data, message="Report retrieved.")


@reports_router.post(
    "/{report_id}/review",
    summary="Комментарий и оценка отчёта руководителем",
    description="Комментарий — tasks.update или tasks.approve; оценка 0–100 — tasks.approve.",
    responses={
        200: success_example(REPORT, "Report reviewed."),
        **COMMON_ERRORS,
        404: error_examples(DailyReportNotFoundException),
    },
)
async def review_report(
    report_id: int, data: DailyReportReviewDTO, db: DBDep, user: CurrentUserDep
):
    result = await DailyReportService(db).review(user, report_id, data)
    return ResponseBuilder.success(data=result, message="Report reviewed.")


# ---------- уведомления ----------


@notifications_router.get(
    "",
    summary="Мои уведомления",
    description="Новые сверху. Текст строит интерфейс по `type` и `params`.",
    responses={200: paginated_example(NOTIFICATION, "Notifications retrieved."), **COMMON_ERRORS},
)
async def get_notifications(
    db: DBDep,
    user: CurrentUserDep,
    pagination: PaginationDep,
    filters: Annotated[NotificationFilterDTO, Depends()],
):
    data = await NotificationService(db).get_page(
        user, filters, pagination.page, pagination.per_page
    )
    return ResponseBuilder.success(data=data, message="Notifications retrieved.")


@notifications_router.get(
    "/unread-count",
    summary="Число непрочитанных уведомлений",
    responses={200: success_example({"count": 3}, "Unread count."), **COMMON_ERRORS},
)
async def get_unread_count(db: DBDep, user: CurrentUserDep):
    count = await NotificationService(db).unread_count(user)
    return ResponseBuilder.success(data={"count": count}, message="Unread count.")


@notifications_router.post(
    "/read-all",
    summary="Отметить все прочитанными",
    responses={**COMMON_ERRORS},
)
async def read_all(db: DBDep, user: CurrentUserDep):
    count = await NotificationService(db).mark_all_read(user)
    return ResponseBuilder.success(data={"count": count}, message="Notifications read.")


@notifications_router.post(
    "/{notification_id}/read",
    summary="Отметить прочитанным",
    responses={**COMMON_ERRORS, 404: error_examples(NotificationNotFoundException)},
)
async def read_one(notification_id: int, db: DBDep, user: CurrentUserDep):
    await NotificationService(db).mark_read(user, notification_id)
    return ResponseBuilder.success(message="Notification read.")
