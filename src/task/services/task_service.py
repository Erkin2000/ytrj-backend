"""Задачи: постановка, жизненный цикл TODO → IN_PROGRESS → REVIEW → DONE, оценка 0–100%.

Права: участник задачи (постановщик, исполнитель, проверяющий) работает со своей задачей
без особых прав; tasks.* дают то же над чужими задачами. Заявителю задачи недоступны.
"""

from datetime import timedelta

from fastapi import UploadFile
from sqlalchemy import Select, and_, func, or_, select

from src.account.models.user_model import UserORM
from src.account.schemas.user_schema import CurrentUserDTO
from src.application.mappers import actor
from src.common.responses.exceptions import (
    PermissionDeniedException,
    TaskAcceptCommentRequiredException,
    TaskAccessDeniedException,
    TaskAssigneeException,
    TaskAttachmentNotFoundException,
    TaskChecklistItemNotFoundException,
    TaskDatesException,
    TaskDepartmentHeadException,
    TaskDepartmentMemberException,
    TaskDepartmentNotFoundException,
    TaskDueDateRequiredException,
    TaskNotFoundException,
    TaskOpenLimitException,
    TaskProjectNotFoundException,
    TaskResultNoteRequiredException,
    TaskReviewReasonRequiredException,
    TaskReviewScoreRequiredException,
    TaskSelfReviewException,
    TaskTransitionException,
)
from src.hr.enums import EmployeeStatus
from src.hr.models.hr_model import HrDepartmentORM, HrEmployeeORM
from src.hr.storage import read_checked
from src.task import config
from src.task.enums import (
    CLOSED_STATUSES,
    OPEN_STATUSES,
    WORK_STATUSES,
    NotificationType,
    ReturnSource,
    ReviewOutcome,
    TaskEventType,
    TaskScope,
    TaskStatus,
)
from src.task.models.task_model import (
    TaskAttachmentORM,
    TaskChecklistItemORM,
    TaskCommentORM,
    TaskEventORM,
    TaskORM,
    TaskProjectORM,
)
from src.task.schemas.task_schema import (
    ChecklistItemCreateDTO,
    ChecklistItemUpdateDTO,
    TaskAcceptDTO,
    TaskBoardDTO,
    TaskBoardFilterDTO,
    TaskCanDTO,
    TaskCommentCreateDTO,
    TaskCommentDTO,
    TaskCreateDTO,
    TaskDelegateDTO,
    TaskDepartmentDTO,
    TaskDTO,
    TaskEventDTO,
    TaskFilterDTO,
    TaskListItemDTO,
    TaskMoveDTO,
    TaskPeopleFilterDTO,
    TaskPersonDTO,
    TaskProgressDTO,
    TaskRejectDTO,
    TaskReturnDTO,
    TaskReviewDTO,
    TaskSubmitDTO,
    TaskUpdateDTO,
)
from src.task.services.common import (
    attachment_dtos,
    checklist_dtos,
    department_head_user_id,
    department_member_ids,
    due_moment,
    ensure_staff,
    headed_department_ids,
    hr_cards,
    is_staff_user,
    manager_of,
    notify,
    overdue_clause,
    person,
    staff_users_stmt,
    task_item,
    task_link,
    utcnow,
)
from src.task.storage import TaskFileStorage
from src.utils.base_service import BaseService


def can(user: CurrentUserDTO, code: str) -> bool:
    return user.has_permission(code)


def is_head_user(user: CurrentUserDTO) -> bool:
    """Руководитель (rahbar) по настройкам задач: его возврат — «Rahbar qaytardi»."""
    return user.id in config.current().tasks.head_user_ids


class TaskService(BaseService):
    # Отделы, которыми руководит текущий пользователь (с подотделами): глава видит задачи
    # своего отдела и передаёт их сотрудникам. Загружается один раз на запрос.
    _headed: set[int] | None = None

    async def _load_headed(self, user: CurrentUserDTO) -> set[int]:
        if self._headed is None:
            self._headed = await headed_department_ids(self.db.session, user.id)
        return self._headed

    def _heads(self, task: TaskORM) -> bool:
        return task.department_id is not None and task.department_id in (self._headed or set())

    # ---------- права над задачей ----------

    def _can(self, user: CurrentUserDTO, task: TaskORM) -> TaskCanDTO:
        uid = user.id
        is_creator = task.creator_id == uid
        is_assignee = task.assignee_id == uid
        is_reviewer = task.reviewer_id == uid
        is_head = self._heads(task)
        participant = uid in task.participant_ids or is_head
        manage = can(user, "tasks.update")
        status = TaskStatus(task.status)
        is_open = status in OPEN_STATUSES
        work = (is_assignee or manage) and status in WORK_STATUSES
        reviewer = (
            not is_assignee
            and (is_reviewer or can(user, "tasks.approve"))
            and status == TaskStatus.REVIEW
        )
        reject = not is_assignee and can(user, "tasks.reject") and status == TaskStatus.REVIEW
        return TaskCanDTO(
            edit=(is_creator or manage) and is_open,
            delete=can(user, "tasks.delete") or (is_creator and status == TaskStatus.TODO),
            start=(is_assignee or manage) and status in (TaskStatus.TODO, TaskStatus.RETURNED),
            progress=work,
            submit=work,
            review=reviewer,
            cancel=(is_creator or manage) and is_open,
            reopen=(is_creator or is_reviewer or manage) and status in CLOSED_STATUSES,
            comment=participant or can(user, "tasks.read"),
            attach=(participant or manage) and is_open,
            checklist=(is_creator or is_assignee or manage) and is_open,
            delegate=task.department_id is not None
            and (is_head or is_creator or manage)
            and status in WORK_STATUSES,
            reject=reject,
            reject_on_behalf=(reject or reviewer) and not is_head_user(user),
        )

    def _require(self, allowed: bool) -> None:
        if not allowed:
            raise TaskAccessDeniedException()

    async def _get(self, task_id: int) -> TaskORM:
        task = await self.db.session.scalar(
            select(TaskORM).where(TaskORM.id == task_id).execution_options(populate_existing=True)
        )
        if task is None:
            raise TaskNotFoundException()
        return task

    async def _get_visible(self, user: CurrentUserDTO, task_id: int) -> TaskORM:
        ensure_staff(user)
        await self._load_headed(user)
        task = await self._get(task_id)
        if (
            user.id not in task.participant_ids
            and not self._heads(task)
            and not can(user, "tasks.read")
            and not (
                can(user, "tasks.reject")
                and task.status in (TaskStatus.REVIEW, TaskStatus.RETURNED)
            )
        ):
            # Чужая задача без права просмотра — как будто её нет.
            raise TaskNotFoundException()
        return task

    def _event(self, task: TaskORM, user: CurrentUserDTO, type_: TaskEventType, **data) -> None:
        self.db.session.add(TaskEventORM(task_id=task.id, actor_id=user.id, type=type_, data=data))

    async def _detail(self, user: CurrentUserDTO, task_id: int) -> TaskDTO:
        await self._load_headed(user)
        task = await self._get(task_id)
        item = task_item(task)
        return TaskDTO(
            **item.model_dump(),
            description=task.description,
            checklist=checklist_dtos(task),
            attachments=attachment_dtos(task),
            started_at=task.started_at,
            submitted_at=task.submitted_at,
            result_note=task.result_note,
            review_comment=task.review_comment,
            reviewed_by=actor(task.reviewed_by),
            reviewed_at=task.reviewed_at,
            score_penalty=task.score_penalty,
            next_penalty=config.current().tasks.penalty(task.rework_count, task.fail_count or 0),
            can=self._can(user, task),
        )

    # ---------- люди ----------

    async def people(
        self, user: CurrentUserDTO, filters: TaskPeopleFilterDTO
    ) -> list[TaskPersonDTO]:
        ensure_staff(user)
        # Only real staff: accounts linked to an active HR card. Test and service logins have
        # no card and stay out of the pickers. Sorted by department, so the list groups by it.
        stmt = (
            staff_users_stmt()
            .join(HrEmployeeORM, HrEmployeeORM.user_id == UserORM.id)
            .outerjoin(HrDepartmentORM, HrDepartmentORM.id == HrEmployeeORM.department_id)
            .where(HrEmployeeORM.status == EmployeeStatus.ACTIVE)
            .order_by(
                HrDepartmentORM.name.is_(None),
                HrDepartmentORM.name,
                func.coalesce(UserORM.full_name, HrEmployeeORM.full_name),
                UserORM.id,
            )
            .limit(300)
        )
        if filters.search:
            pattern = f"%{filters.search.strip()}%"
            stmt = stmt.where(
                or_(
                    UserORM.full_name.ilike(pattern),
                    UserORM.username.ilike(pattern),
                    HrEmployeeORM.full_name.ilike(pattern),
                )
            )
        if filters.department_id is not None:
            members = await department_member_ids(self.db.session, filters.department_id)
            stmt = stmt.where(UserORM.id.in_(members or {0}))
        # A user with two cards would come twice
        users = list(dict.fromkeys(await self.db.session.scalars(stmt)))
        cards = await hr_cards(self.db.session, [u.id for u in users])
        return [person(u, cards.get(u.id)) for u in users]

    async def _check_person(self, user_id: int | None) -> None:
        if user_id is not None and not await is_staff_user(self.db.session, user_id):
            raise TaskAssigneeException()

    async def _check_open_limit(self, assignee_id: int) -> None:
        limit = config.current().tasks.max_open_per_assignee
        if not limit:
            return
        count = await self.db.session.scalar(
            select(func.count())
            .select_from(TaskORM)
            .where(
                TaskORM.assignee_id == assignee_id,
                TaskORM.status.in_([s.value for s in OPEN_STATUSES]),
            )
        )
        if (count or 0) >= limit:
            raise TaskOpenLimitException()

    async def _check_project(self, project_id: int | None) -> None:
        if project_id is not None:
            project = await self.db.session.get(TaskProjectORM, project_id)
            if project is None or project.archived:
                raise TaskProjectNotFoundException()

    # ---------- списки ----------

    def _scope(self, stmt: Select, user: CurrentUserDTO, scope: TaskScope) -> Select:
        uid = user.id
        match scope:
            case TaskScope.ALL:
                if not can(user, "tasks.read"):
                    raise PermissionDeniedException()
                return stmt
            case TaskScope.ASSIGNED:
                return stmt.where(TaskORM.assignee_id == uid)
            case TaskScope.CREATED:
                return stmt.where(TaskORM.creator_id == uid)
            case TaskScope.REVIEW:
                mine = TaskORM.reviewer_id == uid
                if can(user, "tasks.reject"):
                    # Руководитель и проверяющий с правом отказа видят всё на проверке.
                    mine = TaskORM.id.is_not(None)
                elif can(user, "tasks.approve"):
                    mine = or_(mine, TaskORM.reviewer_id.is_(None))
                return stmt.where(
                    TaskORM.status == TaskStatus.REVIEW, TaskORM.assignee_id != uid, mine
                )
            case TaskScope.DEPARTMENT:
                return stmt.where(TaskORM.department_id.in_(self._headed or {0}))
            case _:
                return stmt.where(
                    or_(
                        TaskORM.creator_id == uid,
                        TaskORM.assignee_id == uid,
                        TaskORM.reviewer_id == uid,
                        TaskORM.department_id.in_(self._headed or {0}),
                    )
                )

    def _common_filters(
        self,
        stmt: Select,
        assignee_id: int | None,
        project_id: int | None,
        department_id: int | None,
        search: str | None,
    ) -> Select:
        if assignee_id is not None:
            stmt = stmt.where(TaskORM.assignee_id == assignee_id)
        if project_id is not None:
            stmt = stmt.where(TaskORM.project_id == project_id)
        if department_id is not None:
            in_department = select(HrEmployeeORM.user_id).where(
                HrEmployeeORM.department_id == department_id
            )
            stmt = stmt.where(
                or_(TaskORM.assignee_id.in_(in_department), TaskORM.department_id == department_id)
            )
        if search:
            stmt = stmt.where(TaskORM.title.ilike(f"%{search.strip()}%"))
        return stmt

    async def get_page(
        self, user: CurrentUserDTO, filters: TaskFilterDTO, page: int | None, per_page: int | None
    ) -> dict:
        ensure_staff(user)
        await self._load_headed(user)
        stmt = self._scope(select(TaskORM), user, filters.scope)
        stmt = self._common_filters(
            stmt, filters.assignee_id, filters.project_id, filters.department_id, filters.search
        )
        if filters.statuses:
            stmt = stmt.where(TaskORM.status.in_(filters.statuses))
        if filters.priority:
            stmt = stmt.where(TaskORM.priority == filters.priority)
        if filters.overdue:
            stmt = stmt.where(
                overdue_clause(),
                TaskORM.status.not_in([s.value for s in CLOSED_STATUSES]),
            )
        closed = TaskORM.status.in_([s.value for s in CLOSED_STATUSES])
        stmt = stmt.order_by(
            closed,  # открытые выше
            TaskORM.due_date.asc().nulls_last(),
            TaskORM.id.desc(),
        )

        total = await self.db.session.scalar(
            select(func.count()).select_from(stmt.order_by(None).subquery())
        )
        if page and per_page:
            stmt = stmt.offset((page - 1) * per_page).limit(per_page)
        items = [task_item(t) for t in (await self.db.session.scalars(stmt)).unique()]
        total = total or 0
        return {
            "items": items,
            "pagination": {
                "page": page or 1,
                "per_page": per_page or total,
                "total": total,
                "pages": -(-total // per_page) if per_page else 1,
            },
        }

    async def board(self, user: CurrentUserDTO, filters: TaskBoardFilterDTO) -> TaskBoardDTO:
        ensure_staff(user)
        await self._load_headed(user)
        stmt = self._scope(select(TaskORM), user, filters.scope)
        stmt = self._common_filters(
            stmt, filters.assignee_id, filters.project_id, filters.department_id, filters.search
        )
        since = utcnow() - timedelta(days=config.current().board.done_days)
        stmt = stmt.where(
            or_(
                TaskORM.status.in_([s.value for s in OPEN_STATUSES]),
                and_(TaskORM.status == TaskStatus.DONE, TaskORM.completed_at >= since),
            )
        ).order_by(TaskORM.position, TaskORM.id)
        columns: dict[TaskStatus, list[TaskListItemDTO]] = {
            status: [] for status in (*OPEN_STATUSES, TaskStatus.DONE)
        }
        for task in (await self.db.session.scalars(stmt)).unique():
            column = columns[TaskStatus(task.status)]
            if len(column) < config.current().board.column_limit:
                column.append(task_item(task))
        # Завершённые — свежие сверху.
        columns[TaskStatus.DONE].sort(key=lambda t: t.completed_at or t.updated_at, reverse=True)
        return TaskBoardDTO(columns=columns)

    # ---------- создание и изменение ----------

    async def _next_position(self, status: TaskStatus) -> float:
        lowest = await self.db.session.scalar(
            select(func.min(TaskORM.position)).where(TaskORM.status == status)
        )
        return (lowest or 0) - 1

    async def _department_assignee(self, department_id: int, assignee_id: int | None) -> int:
        """Исполнитель задачи отделу: указанный сотрудник отдела или глава отдела."""
        department = await self.db.session.get(HrDepartmentORM, department_id)
        if department is None:
            raise TaskDepartmentNotFoundException()
        if assignee_id is None:
            head = await department_head_user_id(self.db.session, department_id)
            if head is None or not await is_staff_user(self.db.session, head):
                raise TaskDepartmentHeadException()
            return head
        if assignee_id not in await department_member_ids(self.db.session, department_id):
            raise TaskDepartmentMemberException()
        return assignee_id

    async def create(self, user: CurrentUserDTO, data: TaskCreateDTO) -> TaskDTO:
        ensure_staff(user)
        if data.department_id is not None:
            if not can(user, "tasks.create"):
                raise PermissionDeniedException()
            assignee_id = await self._department_assignee(data.department_id, data.assignee_id)
        else:
            assignee_id = data.assignee_id or user.id
        if assignee_id != user.id and not can(user, "tasks.create"):
            raise PermissionDeniedException()
        await self._check_person(assignee_id)
        rules = config.current().tasks
        if rules.require_due_date and data.due_date is None:
            raise TaskDueDateRequiredException()
        if data.start_date and data.due_date and data.due_date < data.start_date:
            raise TaskDatesException()
        await self._check_open_limit(assignee_id)

        reviewer_id = data.reviewer_id
        if reviewer_id is None:
            reviewer_id = (
                user.id
                if assignee_id != user.id
                else await manager_of(self.db.session, assignee_id)
            )
        if reviewer_id == assignee_id:
            raise TaskSelfReviewException()
        await self._check_person(reviewer_id)
        await self._check_project(data.project_id)

        task = TaskORM(
            title=data.title,
            description=data.description or None,
            status=TaskStatus.TODO,
            priority=data.priority or rules.default_priority,
            creator_id=user.id,
            assignee_id=assignee_id,
            reviewer_id=reviewer_id,
            project_id=data.project_id,
            department_id=data.department_id,
            labels=data.labels,
            start_date=data.start_date,
            due_date=data.due_date,
            due_time=data.due_time if data.due_date else None,
            progress=0,
            position=await self._next_position(TaskStatus.TODO),
            checklist=[
                TaskChecklistItemORM(text=text, position=i) for i, text in enumerate(data.checklist)
            ],
        )
        self.db.session.add(task)
        await self.db.session.flush()
        self._event(task, user, TaskEventType.CREATED)
        notify(
            self.db.session,
            [assignee_id],
            NotificationType.TASK_ASSIGNED,
            await self._assigned_params(task, user),
            task_link(task.id),
            exclude=user.id,
        )
        await self.db.commit()
        return await self._detail(user, task.id)

    async def _assigned_params(self, task: TaskORM, user: CurrentUserDTO) -> dict:
        params = {"task_id": task.id, "title": task.title, "by": user.full_name or user.username}
        if task.department_id is not None:
            department = await self.db.session.get(HrDepartmentORM, task.department_id)
            if department is not None:
                params["department"] = department.name
        return params

    async def get_detail(self, user: CurrentUserDTO, task_id: int) -> TaskDTO:
        await self._get_visible(user, task_id)
        return await self._detail(user, task_id)

    async def update(self, user: CurrentUserDTO, task_id: int, data: TaskUpdateDTO) -> TaskDTO:
        task = await self._get_visible(user, task_id)
        self._require(self._can(user, task).edit)
        fields = data.model_fields_set
        changed: list[str] = []

        if "department_id" in fields and data.department_id != task.department_id:
            if data.department_id is not None:
                if not (can(user, "tasks.create") or can(user, "tasks.update")):
                    raise PermissionDeniedException()
                target = data.assignee_id if "assignee_id" in fields else None
                data.assignee_id = await self._department_assignee(data.department_id, target)
                fields = fields | {"assignee_id"}
            task.department_id = data.department_id
            changed.append("department")
        elif (
            "assignee_id" in fields
            and task.department_id is not None
            and data.assignee_id is not None
            and data.assignee_id != task.assignee_id
        ):
            # Задача отделу остаётся в отделе: исполнитель — его сотрудник.
            await self._department_assignee(task.department_id, data.assignee_id)
        if "assignee_id" in fields and data.assignee_id != task.assignee_id:
            if data.assignee_id is None:
                raise TaskAssigneeException()
            if data.assignee_id != user.id and not (
                can(user, "tasks.create") or can(user, "tasks.update")
            ):
                raise PermissionDeniedException()
            await self._check_person(data.assignee_id)
            if task.status not in CLOSED_STATUSES:
                await self._check_open_limit(data.assignee_id)
            task.assignee_id = data.assignee_id
            changed.append("assignee")
            notify(
                self.db.session,
                [data.assignee_id],
                NotificationType.TASK_ASSIGNED,
                {"task_id": task.id, "title": task.title, "by": user.full_name or user.username},
                task_link(task.id),
                exclude=user.id,
            )
        if "reviewer_id" in fields and data.reviewer_id != task.reviewer_id:
            await self._check_person(data.reviewer_id)
            task.reviewer_id = data.reviewer_id
            changed.append("reviewer")
        if task.reviewer_id is not None and task.reviewer_id == task.assignee_id:
            raise TaskSelfReviewException()
        if "project_id" in fields and data.project_id != task.project_id:
            await self._check_project(data.project_id)
            task.project_id = data.project_id
            changed.append("project")

        for name in ("title", "priority", "labels"):
            value = getattr(data, name)
            if name in fields and value is not None and value != getattr(task, name):
                setattr(task, name, value)
                changed.append(name)
        for name in ("description", "start_date", "due_date", "due_time"):
            value = getattr(data, name)
            if name in fields and value != getattr(task, name):
                setattr(task, name, value if value != "" else None)
                changed.append(name)
        if task.start_date and task.due_date and task.due_date < task.start_date:
            raise TaskDatesException()
        if task.due_date is None:
            task.due_time = None

        if changed:
            event = TaskEventType.ASSIGNED if changed == ["assignee"] else TaskEventType.UPDATED
            self._event(task, user, event, fields=changed)
        await self.db.commit()
        return await self._detail(user, task_id)

    async def delegate(self, user: CurrentUserDTO, task_id: int, data: TaskDelegateDTO) -> TaskDTO:
        """Глава отдела (или постановщик, или tasks.update) передаёт задачу отдела
        сотруднику этого отдела; глава по-прежнему видит задачу и может передать снова."""
        task = await self._get_visible(user, task_id)
        if task.department_id is None:
            raise TaskTransitionException()
        self._require(self._can(user, task).delegate)
        if data.assignee_id == task.assignee_id:
            return await self._detail(user, task_id)
        await self._department_assignee(task.department_id, data.assignee_id)
        await self._check_person(data.assignee_id)
        if task.reviewer_id is not None and task.reviewer_id == data.assignee_id:
            raise TaskSelfReviewException()
        await self._check_open_limit(data.assignee_id)
        previous = task.assignee_id
        task.assignee_id = data.assignee_id
        self._event(
            task,
            user,
            TaskEventType.ASSIGNED,
            fields=["assignee"],
            before=previous,
            after=data.assignee_id,
            delegated=True,
        )
        notify(
            self.db.session,
            [data.assignee_id],
            NotificationType.TASK_ASSIGNED,
            await self._assigned_params(task, user),
            task_link(task.id),
            exclude=user.id,
        )
        await self.db.commit()
        return await self._detail(user, task_id)

    async def departments(self, user: CurrentUserDTO) -> list[TaskDepartmentDTO]:
        """Отделы из кадров с главой и числом сотрудников — для постановки задачи отделу."""
        ensure_staff(user)
        rows = list(
            await self.db.session.scalars(
                select(HrDepartmentORM).order_by(HrDepartmentORM.sort_order, HrDepartmentORM.name)
            )
        )
        heads = {d.id: await department_head_user_id(self.db.session, d.id) for d in rows}
        users = {
            u.id: u
            for u in await self.db.session.scalars(
                staff_users_stmt().where(UserORM.id.in_({h for h in heads.values() if h} or {0}))
            )
        }
        cards = await hr_cards(self.db.session, users)
        result = []
        for department in rows:
            head_id = heads[department.id]
            head = users.get(head_id) if head_id else None
            result.append(
                TaskDepartmentDTO(
                    id=department.id,
                    name=department.name,
                    parent_id=department.parent_id,
                    head=person(head, cards.get(head.id)) if head else None,
                    members=len(await department_member_ids(self.db.session, department.id)),
                )
            )
        return result

    async def delete(self, user: CurrentUserDTO, task_id: int) -> None:
        task = await self._get_visible(user, task_id)
        self._require(self._can(user, task).delete)
        await self.db.session.delete(task)
        await self.db.commit()
        await TaskFileStorage().delete_task_dir(task_id)

    # ---------- жизненный цикл ----------

    async def start(self, user: CurrentUserDTO, task_id: int) -> TaskDTO:
        task = await self._get_visible(user, task_id)
        if task.status not in (TaskStatus.TODO, TaskStatus.RETURNED):
            raise TaskTransitionException()
        self._require(self._can(user, task).start)
        self._to_in_progress(task)
        self._event(task, user, TaskEventType.STARTED)
        await self.db.commit()
        return await self._detail(user, task_id)

    def _to_in_progress(self, task: TaskORM) -> None:
        task.status = TaskStatus.IN_PROGRESS
        task.started_at = task.started_at or utcnow()

    async def set_progress(
        self, user: CurrentUserDTO, task_id: int, data: TaskProgressDTO
    ) -> TaskDTO:
        task = await self._get_visible(user, task_id)
        if task.status not in WORK_STATUSES:
            raise TaskTransitionException()
        self._require(self._can(user, task).progress)
        self.apply_progress(task, user, data.progress)
        await self.db.commit()
        return await self._detail(user, task_id)

    def apply_progress(self, task: TaskORM, user: CurrentUserDTO, progress: int) -> None:
        """Прогресс исполнителя; ненулевой прогресс переводит задачу «в работу»."""
        if progress == task.progress:
            return
        if progress > 0 and task.status == TaskStatus.TODO:
            self._to_in_progress(task)
        self._event(task, user, TaskEventType.PROGRESS, before=task.progress, after=progress)
        task.progress = progress

    async def submit(self, user: CurrentUserDTO, task_id: int, data: TaskSubmitDTO) -> TaskDTO:
        task = await self._get_visible(user, task_id)
        if task.status not in WORK_STATUSES:
            raise TaskTransitionException()
        self._require(self._can(user, task).submit)
        if config.current().tasks.require_result_note and not (data.result_note or "").strip():
            raise TaskResultNoteRequiredException()
        self.apply_submit(task, user, data.result_note)
        await self.db.commit()
        return await self._detail(user, task_id)

    def apply_submit(self, task: TaskORM, user: CurrentUserDTO, note: str | None) -> None:
        task.status = TaskStatus.REVIEW
        task.started_at = task.started_at or utcnow()
        task.submitted_at = utcnow()
        task.progress = 100
        if note:
            task.result_note = note
        task.position = 0
        self._event(task, user, TaskEventType.SUBMITTED, note=note)
        params = {"task_id": task.id, "title": task.title, "by": user.full_name or user.username}
        if task.reviewer_id:
            notify(
                self.db.session,
                [task.reviewer_id],
                NotificationType.TASK_SUBMITTED,
                params,
                task_link(task.id),
                exclude=user.id,
            )

    async def accept(self, user: CurrentUserDTO, task_id: int, data: TaskAcceptDTO) -> TaskDTO:
        """Старый эндпоинт: то же, что review с GOOD."""
        return await self.review(
            user,
            task_id,
            TaskReviewDTO(outcome=ReviewOutcome.GOOD, score=data.score, comment=data.comment),
        )

    async def return_for_rework(
        self, user: CurrentUserDTO, task_id: int, data: TaskReturnDTO
    ) -> TaskDTO:
        """Старый эндпоинт: то же, что review с RETURNED."""
        return await self.review(
            user, task_id, TaskReviewDTO(outcome=ReviewOutcome.RETURNED, comment=data.comment)
        )

    async def review(self, user: CurrentUserDTO, task_id: int, data: TaskReviewDTO) -> TaskDTO:
        """Итог проверки: «Yaxshi bajarildi» (принять с оценкой), «Rahbar qaytardi»
        (на доработку), «Bajarilmadi» (вернуть исполнителю, провал для KPI).
        Возвраты и «не выполнено» снижают итоговую оценку при приёмке."""
        task = await self._get_visible(user, task_id)
        if task.status != TaskStatus.REVIEW:
            raise TaskTransitionException()
        if task.assignee_id == user.id:
            raise TaskSelfReviewException()
        self._require(self._can(user, task).review)
        comment = (data.comment or "").strip() or None
        if data.outcome == ReviewOutcome.GOOD:
            self._accept(task, user, data.score, comment)
        else:
            if comment is None:
                raise TaskReviewReasonRequiredException()
            self._send_back(task, user, data.outcome, comment, data.on_behalf_of_head)
        await self.db.commit()
        return await self._detail(user, task_id)

    async def reject(self, user: CurrentUserDTO, task_id: int, data: TaskRejectDTO) -> TaskDTO:
        """Отказ: руководитель (или проверяющий — от своего имени или «Rahbar nomidan»)
        возвращает задачу с проверки исполнителю со статусом RETURNED и причиной.
        Как и возврат, снижает итоговую оценку при приёмке."""
        task = await self._get_visible(user, task_id)
        if task.status != TaskStatus.REVIEW:
            raise TaskTransitionException()
        if task.assignee_id == user.id:
            raise TaskSelfReviewException()
        if not can(user, "tasks.reject"):
            raise PermissionDeniedException()
        comment = (data.comment or "").strip()
        if not comment:
            raise TaskReviewReasonRequiredException()
        self._send_back(
            task, user, ReviewOutcome.RETURNED, comment, data.on_behalf_of_head, rejected=True
        )
        await self.db.commit()
        return await self._detail(user, task_id)

    def _mark_reviewed(
        self, task: TaskORM, user: CurrentUserDTO, outcome: ReviewOutcome, comment: str | None
    ) -> None:
        task.review_outcome = outcome
        task.review_comment = comment
        task.reviewed_by_id = user.id
        task.reviewed_at = utcnow()

    def _accept(
        self, task: TaskORM, user: CurrentUserDTO, score: int | None, comment: str | None
    ) -> None:
        if score is None:
            raise TaskReviewScoreRequiredException()
        rules = config.current().tasks
        if rules.require_accept_comment and comment is None:
            raise TaskAcceptCommentRequiredException()
        penalty = min(score, rules.penalty(task.rework_count, task.fail_count or 0))
        final = score - penalty
        self._mark_reviewed(task, user, ReviewOutcome.GOOD, comment)
        task.status = TaskStatus.DONE
        task.score = final
        task.score_penalty = penalty
        task.completed_at = task.reviewed_at
        # «В срок» — сдано на проверку не позже срока (ожидание проверки исполнителю не в минус).
        deadline = due_moment(task.due_date, task.due_time)
        task.on_time = deadline is None or (task.submitted_at or task.reviewed_at) <= deadline
        self._event(
            task,
            user,
            TaskEventType.ACCEPTED,
            score=final,
            given=score,
            penalty=penalty,
            comment=comment,
        )
        notify(
            self.db.session,
            [task.assignee_id],
            NotificationType.TASK_ACCEPTED,
            {"task_id": task.id, "title": task.title, "score": final},
            task_link(task.id),
            exclude=user.id,
        )

    def _send_back(
        self,
        task: TaskORM,
        user: CurrentUserDTO,
        outcome: ReviewOutcome,
        comment: str,
        on_behalf_of_head: bool = False,
        rejected: bool = False,
    ) -> None:
        """Вернуть исполнителю. «Не выполнено» — снова «в работе» (провал для KPI);
        возврат и отказ — статус RETURNED с отметкой, кто вернул: руководитель
        (сам или от его имени) или проверяющий."""
        not_done = outcome == ReviewOutcome.NOT_DONE
        self._mark_reviewed(task, user, outcome, comment)
        task.progress = min(task.progress, 90)
        params = {"task_id": task.id, "title": task.title, "comment": comment[:200]}
        if not_done:
            task.status = TaskStatus.IN_PROGRESS
            task.fail_count = (task.fail_count or 0) + 1
            task.return_source = None
            task.returned_on_behalf = False
            self._event(task, user, TaskEventType.NOT_DONE, comment=comment)
        else:
            head = is_head_user(user)
            on_behalf = on_behalf_of_head and not head
            source = ReturnSource.HEAD if head or on_behalf else ReturnSource.CHECKER
            task.status = TaskStatus.RETURNED
            task.rework_count += 1
            task.return_source = source
            task.returned_on_behalf = on_behalf
            self._event(
                task,
                user,
                TaskEventType.REJECTED if rejected else TaskEventType.RETURNED,
                comment=comment,
                source=source,
                on_behalf=on_behalf,
            )
            params |= {"source": source, "on_behalf": on_behalf}
        task.position = 0
        notify(
            self.db.session,
            [task.assignee_id],
            NotificationType.TASK_NOT_DONE if not_done else NotificationType.TASK_RETURNED,
            params,
            task_link(task.id),
            exclude=user.id,
        )

    async def cancel(self, user: CurrentUserDTO, task_id: int) -> TaskDTO:
        task = await self._get_visible(user, task_id)
        if task.status in CLOSED_STATUSES:
            raise TaskTransitionException()
        self._require(self._can(user, task).cancel)
        task.status = TaskStatus.CANCELLED
        task.completed_at = utcnow()
        self._event(task, user, TaskEventType.CANCELLED)
        await self.db.commit()
        return await self._detail(user, task_id)

    async def reopen(self, user: CurrentUserDTO, task_id: int) -> TaskDTO:
        task = await self._get_visible(user, task_id)
        if task.status not in CLOSED_STATUSES:
            raise TaskTransitionException()
        self._require(self._can(user, task).reopen)
        task.status = TaskStatus.IN_PROGRESS
        task.completed_at = None
        task.score = None
        task.score_penalty = None
        task.review_outcome = None
        task.return_source = None
        task.returned_on_behalf = False
        task.on_time = None
        task.reviewed_at = None
        task.reviewed_by_id = None
        task.progress = min(task.progress, 90)
        self._event(task, user, TaskEventType.REOPENED)
        await self.db.commit()
        return await self._detail(user, task_id)

    async def move(self, user: CurrentUserDTO, task_id: int, data: TaskMoveDTO) -> TaskDTO:
        """Перетаскивание на доске: порядок в колонке и переходы TODO ↔ IN_PROGRESS → REVIEW."""
        task = await self._get_visible(user, task_id)
        current = TaskStatus(task.status)
        target = data.status
        rights = self._can(user, task)
        if target == current:
            self._require(user.id in task.participant_ids or can(user, "tasks.update"))
        elif current in (TaskStatus.TODO, TaskStatus.RETURNED) and target == TaskStatus.IN_PROGRESS:
            self._require(rights.start)
            self._to_in_progress(task)
            self._event(task, user, TaskEventType.STARTED)
        elif current == TaskStatus.IN_PROGRESS and target == TaskStatus.TODO:
            self._require(rights.progress)
            task.status = TaskStatus.TODO
        elif current in WORK_STATUSES and target == TaskStatus.REVIEW:
            self._require(rights.submit)
            if config.current().tasks.require_result_note:
                raise TaskResultNoteRequiredException()
            self.apply_submit(task, user, None)
        else:
            raise TaskTransitionException()
        task.position = data.position
        await self.db.commit()
        return await self._detail(user, task_id)

    # ---------- чек-лист ----------

    async def add_checklist_item(
        self, user: CurrentUserDTO, task_id: int, data: ChecklistItemCreateDTO
    ) -> TaskDTO:
        task = await self._get_visible(user, task_id)
        self._require(self._can(user, task).checklist)
        position = max((i.position for i in task.checklist), default=-1) + 1
        task.checklist.append(TaskChecklistItemORM(text=data.text, position=position))
        await self.db.commit()
        return await self._detail(user, task_id)

    async def update_checklist_item(
        self, user: CurrentUserDTO, task_id: int, item_id: int, data: ChecklistItemUpdateDTO
    ) -> TaskDTO:
        task = await self._get_visible(user, task_id)
        self._require(self._can(user, task).checklist)
        item = next((i for i in task.checklist if i.id == item_id), None)
        if item is None:
            raise TaskChecklistItemNotFoundException()
        if data.text is not None:
            item.text = data.text
        if data.done is not None:
            item.done = data.done
        await self.db.commit()
        return await self._detail(user, task_id)

    async def delete_checklist_item(
        self, user: CurrentUserDTO, task_id: int, item_id: int
    ) -> TaskDTO:
        task = await self._get_visible(user, task_id)
        self._require(self._can(user, task).checklist)
        item = next((i for i in task.checklist if i.id == item_id), None)
        if item is None:
            raise TaskChecklistItemNotFoundException()
        task.checklist.remove(item)
        await self.db.commit()
        return await self._detail(user, task_id)

    # ---------- комментарии и журнал ----------

    async def comments(self, user: CurrentUserDTO, task_id: int) -> list[TaskCommentDTO]:
        await self._get_visible(user, task_id)
        rows = await self.db.session.scalars(
            select(TaskCommentORM)
            .where(TaskCommentORM.task_id == task_id)
            .order_by(TaskCommentORM.id)
        )
        return [
            TaskCommentDTO(id=c.id, author=actor(c.author), text=c.text, created_at=c.created_at)
            for c in rows
        ]

    async def add_comment(
        self, user: CurrentUserDTO, task_id: int, data: TaskCommentCreateDTO
    ) -> TaskCommentDTO:
        task = await self._get_visible(user, task_id)
        self._require(self._can(user, task).comment)
        comment = TaskCommentORM(task_id=task.id, author_id=user.id, text=data.text)
        self.db.session.add(comment)
        notify(
            self.db.session,
            task.participant_ids,
            NotificationType.TASK_COMMENTED,
            {
                "task_id": task.id,
                "title": task.title,
                "by": user.full_name or user.username,
                "text": data.text[:200],
            },
            task_link(task.id),
            exclude=user.id,
        )
        await self.db.commit()
        await self.db.session.refresh(comment, ["author"])
        return TaskCommentDTO(
            id=comment.id,
            author=actor(comment.author),
            text=comment.text,
            created_at=comment.created_at,
        )

    async def events(self, user: CurrentUserDTO, task_id: int) -> list[TaskEventDTO]:
        await self._get_visible(user, task_id)
        rows = await self.db.session.scalars(
            select(TaskEventORM).where(TaskEventORM.task_id == task_id).order_by(TaskEventORM.id)
        )
        return [
            TaskEventDTO(
                id=e.id,
                actor=actor(e.actor),
                type=e.type,
                data=e.data or {},
                created_at=e.created_at,
            )
            for e in rows
        ]

    # ---------- файлы ----------

    async def upload(self, user: CurrentUserDTO, task_id: int, upload: UploadFile) -> TaskDTO:
        task = await self._get_visible(user, task_id)
        self._require(self._can(user, task).attach)
        checked = await read_checked(upload)
        storage = TaskFileStorage()
        path = await storage.save(task.id, checked)
        try:
            task.attachments.append(
                TaskAttachmentORM(
                    file_path=path,
                    file_name=checked.file_name,
                    content_type=checked.content_type,
                    file_size=checked.size,
                    sha256=checked.sha256,
                    uploaded_by_id=user.id,
                )
            )
            self._event(task, user, TaskEventType.FILE_ADDED, file=checked.file_name)
            await self.db.commit()
        except Exception:
            await storage.delete(path)
            raise
        return await self._detail(user, task_id)

    async def download(
        self, user: CurrentUserDTO, task_id: int, attachment_id: int
    ) -> tuple[bytes, str, str]:
        task = await self._get_visible(user, task_id)
        attachment = next((a for a in task.attachments if a.id == attachment_id), None)
        if attachment is None:
            raise TaskAttachmentNotFoundException()
        path = TaskFileStorage().absolute_path(attachment.file_path)
        if not path.is_file():
            raise TaskAttachmentNotFoundException()
        return path.read_bytes(), attachment.content_type, attachment.file_name

    async def delete_attachment(
        self, user: CurrentUserDTO, task_id: int, attachment_id: int
    ) -> TaskDTO:
        task = await self._get_visible(user, task_id)
        attachment = next((a for a in task.attachments if a.id == attachment_id), None)
        if attachment is None:
            raise TaskAttachmentNotFoundException()
        self._require(attachment.uploaded_by_id == user.id or can(user, "tasks.update"))
        path = attachment.file_path
        task.attachments.remove(attachment)
        self._event(task, user, TaskEventType.FILE_DELETED, file=attachment.file_name)
        await self.db.commit()
        await TaskFileStorage().delete(path)
        return await self._detail(user, task_id)
