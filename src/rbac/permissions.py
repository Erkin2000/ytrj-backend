"""Каталог прав платформы.

Код права — "<модуль>.<действие>". Действия (ТЗ, п. 2.2 «Роли и RBAC»):
create / read / update / delete / approve управляются раздельно.
Роль с is_superuser=True имеет все права без явного назначения.

При добавлении нового права нужна миграция, которая вставит его в таблицу
permissions (см. src/alembic/versions/*_seed_rbac.py).
"""

from enum import StrEnum


class Module(StrEnum):
    USERS = "users"
    ROLES = "roles"
    BANKS = "banks"
    PRODUCTS = "products"
    APPLICATIONS = "applications"
    FUND_REVIEW = "fund_review"
    SCORING = "scoring"
    BANK_REVIEW = "bank_review"
    COUNCIL_REVIEW = "council_review"
    ALLOCATION = "allocation"
    BULLETINS = "bulletins"
    FAQ = "faq"
    NEWS = "news"
    EVENTS = "events"
    ABOUT = "about"
    COUNCIL_PROFILES = "council_profiles"
    LEADERSHIP = "leadership"
    CONTACTS = "contacts"
    TESTIMONIALS = "testimonials"
    REGISTRY = "registry"
    CONTRACTS = "contracts"
    ACTS = "acts"
    ACT_REVIEW = "act_review"
    ACT_SIGNING = "act_signing"
    HR_EMPLOYEES = "hr_employees"
    HR_PII = "hr_pii"
    HR_FILES = "hr_files"
    HR_DOCUMENTS = "hr_documents"
    HR_TEMPLATES = "hr_templates"
    HR_TASKS = "hr_tasks"
    HR_ATTENDANCE = "hr_attendance"
    HR_AI = "hr_ai"
    HR_SETTINGS = "hr_settings"
    MONITORING = "monitoring"
    YANGI_AVLOD = "yangi_avlod"
    VACANCIES = "vacancies"
    TREASURY = "treasury"
    TASKS = "tasks"
    TASK_SETTINGS = "task_settings"


class Action(StrEnum):
    CREATE = "create"
    READ = "read"
    UPDATE = "update"
    DELETE = "delete"
    APPROVE = "approve"


MODULE_NAMES: dict[Module, str] = {
    Module.USERS: "Пользователи",
    Module.ROLES: "Роли и права",
    Module.BANKS: "Каталог банков",
    Module.PRODUCTS: "Продукты",
    Module.APPLICATIONS: "Заявки",
    Module.FUND_REVIEW: "Рабочее окно Фонда (заявки)",
    Module.SCORING: "Скоринг KATM",
    Module.BANK_REVIEW: "Этап банка",
    Module.COUNCIL_REVIEW: "Этап Совета",
    Module.ALLOCATION: "Выделение ресурсов",
    Module.BULLETINS: "Бюллетени Совета",
    Module.FAQ: "FAQ сайта",
    Module.NEWS: "Новости сайта",
    Module.EVENTS: "События сайта",
    Module.ABOUT: "Страница «О нас»",
    Module.COUNCIL_PROFILES: "Члены Совета на сайте",
    Module.LEADERSHIP: "Руководство на сайте",
    Module.CONTACTS: "Контакты на сайте",
    Module.TESTIMONIALS: "Отзывы на сайте",
    Module.REGISTRY: "Реестр проектов и аналитика",
    Module.CONTRACTS: "Договоры исполнителей",
    Module.ACTS: "Мои акты выполненных работ",
    Module.ACT_REVIEW: "Проверка актов выполненных работ",
    Module.ACT_SIGNING: "Подписание актов руководителем",
    Module.HR_EMPLOYEES: "Кадры: сотрудники",
    Module.HR_PII: "Кадры: паспортные данные",
    Module.HR_FILES: "Кадры: файлы сотрудников",
    Module.HR_DOCUMENTS: "Кадры: кадровые документы",
    Module.HR_TEMPLATES: "Кадры: шаблоны документов",
    Module.HR_TASKS: "Кадры: поручения",
    Module.HR_ATTENDANCE: "Кадры: табель и Verifix",
    Module.HR_AI: "Кадры: ИИ-ассистент",
    Module.HR_SETTINGS: "Кадры: отделы, должности, праздники",
    Module.MONITORING: "Мониторинг «Кўмак» (Google Sheets)",
    Module.YANGI_AVLOD: "Заявки «Yangi avlod tadbirkorlari»",
    Module.VACANCIES: "Вакансии на сайте",
    Module.TREASURY: "Бухгалтерия: казначейские счета",
    Module.TASKS: "Задачи, ежедневные отчёты и KPI",
    Module.TASK_SETTINGS: "Задачи: настройки модуля",
}

ACTION_NAMES: dict[Action, str] = {
    Action.CREATE: "Создание",
    Action.READ: "Просмотр",
    Action.UPDATE: "Изменение",
    Action.DELETE: "Удаление",
    Action.APPROVE: "Утверждение / решение",
}


def permission_code(module: Module | str, action: Action | str) -> str:
    return f"{module}.{action}"


# Полный каталог: code -> (name, description)
PERMISSIONS: dict[str, tuple[str, str]] = {
    "users.create": ("Создание пользователей", "Создание внутренних пользователей"),
    "users.read": ("Просмотр пользователей", "Просмотр, поиск и фильтрация профилей"),
    "users.update": ("Изменение пользователей", "Назначение роли, scope, блокировка"),
    "users.delete": ("Удаление пользователей", "Удаление профилей"),
    "roles.create": ("Создание ролей", "Ведение каталога ролей"),
    "roles.read": ("Просмотр ролей", "Просмотр ролей и матрицы прав"),
    "roles.update": ("Изменение ролей", "Настройка разрешений роли по модулям"),
    "roles.delete": ("Удаление ролей", "Удаление ролей без пользователей"),
    "banks.create": ("Добавление банков", "Ведение каталога банков"),
    "banks.read": ("Просмотр банков", "Каталог банков-партнёров"),
    "banks.update": ("Изменение банков", "Правила выбора банка по типу субъекта"),
    "banks.delete": ("Удаление банков", "Деактивация банков"),
    "products.create": ("Создание продуктов", "Новый продукт и копия существующего"),
    "products.read": ("Просмотр продуктов", "Каталог продуктов; заявитель видит опубликованные"),
    "products.update": ("Изменение продуктов", "Названия, банки, сроки, этапы и поля анкеты"),
    "products.delete": ("Удаление продуктов", "Удаление продукта без заявок"),
    "products.approve": ("Публикация продуктов", "Публикация и снятие с публикации"),
    "applications.create": ("Создание заявки", "Подача заявки заявителем"),
    "applications.read": ("Просмотр заявок", "Просмотр заявок в рамках scope"),
    "applications.update": ("Изменение заявки", "Редактирование черновика, запрос дополнений"),
    "applications.delete": ("Удаление заявки", "Удаление черновика"),
    "applications.approve": ("Направление в Совет", "Подготовка и отправка заявки в Совет"),
    "fund_review.read": (
        "Заявки в рабочем окне Фонда",
        "Список, счётчики и карточки заявок Фонда (/fund/applications)",
    ),
    "fund_review.approve": ("Отказ Фонда по заявке", "Отклонить заявку до Совета с причиной"),
    "scoring.read": ("Просмотр скоринга", "Полные причины результата KATM"),
    "scoring.update": ("Повторный скоринг", "Повторная обработка после технической ошибки"),
    "bank_review.read": ("Просмотр заявок банка", "Заявки, направленные в банк сотрудника"),
    "bank_review.update": ("Приём заявки банком", "Принять заявку в рассмотрение"),
    "bank_review.approve": ("Решение банка", "Одобрение или отказ с причиной"),
    "council_review.read": ("Просмотр заявок Совета", "Заявки, направленные члену Совета"),
    "council_review.approve": ("Решение Совета", "«Согласен» / «Отклоняю» с причиной"),
    "allocation.create": ("Фиксация выделения ресурсов", "Внесение факта выделения ресурсов"),
    "allocation.read": ("Просмотр выделения ресурсов", "Просмотр этапа выделения"),
    "allocation.approve": ("Завершение заявки", "Перевод заявки в COMPLETED"),
    "bulletins.create": ("Создание бюллетеней", "Новый бюллетень для членов Совета"),
    "bulletins.read": ("Просмотр бюллетеней", "Все бюллетени и статус подписания"),
    "bulletins.update": ("Изменение бюллетеней", "Данные, файл и срок подписания бюллетеня"),
    "bulletins.delete": ("Удаление бюллетеней", "Удаление неотправленного бюллетеня"),
    "bulletins.approve": ("Отправка бюллетеней", "Отправка членам Совета и аннулирование"),
    "faq.create": ("Создание вопросов FAQ", "Новый вопрос и ответ для сайта"),
    "faq.read": ("Просмотр вопросов FAQ", "Все вопросы, включая скрытые с сайта"),
    "faq.update": ("Изменение вопросов FAQ", "Текст, порядок и показ на сайте"),
    "faq.delete": ("Удаление вопросов FAQ", "Удаление вопроса"),
    "news.create": ("Создание новостей", "Новая новость: сразу, в выбранное время или черновик"),
    "news.read": ("Просмотр новостей", "Все новости, включая черновики и отложенные"),
    "news.update": ("Изменение новостей", "Текст, дата, фото и публикация"),
    "news.delete": ("Удаление новостей", "Удаление новости вместе с фото"),
    "events.create": ("Создание событий", "Новое событие для сайта"),
    "events.read": ("Просмотр событий", "Все события, включая скрытые"),
    "events.update": ("Изменение событий", "Текст, дата и показ на сайте"),
    "events.delete": ("Удаление событий", "Удаление события"),
    "about.create": ("Создание разделов «О нас»", "Новый раздел страницы «О нас»"),
    "about.read": ("Просмотр разделов «О нас»", "Все разделы, включая скрытые"),
    "about.update": ("Изменение разделов «О нас»", "Текст, порядок и показ на сайте"),
    "about.delete": ("Удаление разделов «О нас»", "Удаление раздела"),
    "council_profiles.create": ("Добавление членов Совета на сайт", "Новая карточка члена Совета"),
    "council_profiles.read": ("Просмотр членов Совета на сайте", "Все карточки, включая скрытые"),
    "council_profiles.update": ("Изменение членов Совета на сайте", "Данные, фото, место в списке"),
    "council_profiles.delete": ("Удаление членов Совета с сайта", "Удаление карточки с фото"),
    "leadership.create": ("Добавление руководства на сайт", "Новая карточка руководителя"),
    "leadership.read": ("Просмотр руководства на сайте", "Все карточки, включая скрытые"),
    "leadership.update": ("Изменение руководства на сайте", "Данные, фото, место в списке"),
    "leadership.delete": ("Удаление руководства с сайта", "Удаление карточки с фото"),
    "contacts.create": ("Добавление контактов на сайт", "Новый телефон и/или email организации"),
    "contacts.read": ("Просмотр контактов сайта", "Все контакты, включая скрытые"),
    "contacts.update": ("Изменение контактов сайта", "Телефон, email, порядок и показ на сайте"),
    "contacts.delete": ("Удаление контактов с сайта", "Удаление контакта"),
    "testimonials.create": ("Добавление отзывов на сайт", "Новый отзыв: фото, Ф.И.О., текст"),
    "testimonials.read": ("Просмотр отзывов на сайте", "Все отзывы, включая скрытые"),
    "testimonials.update": ("Изменение отзывов на сайте", "Текст, фото, порядок и показ"),
    "testimonials.delete": ("Удаление отзывов с сайта", "Удаление отзыва с фото"),
    "registry.create": ("Добавление в реестр проектов", "Новая программа или проект вручную"),
    "registry.read": ("Просмотр реестра и аналитики", "Проекты, программы, итоги и разрезы"),
    "registry.update": ("Изменение реестра проектов", "Данные программы или проекта"),
    "registry.delete": ("Удаление из реестра проектов", "Удаление проекта или пустой программы"),
    "registry.approve": (
        "Импорт Excel в реестр",
        "Загрузка файла отдела с заменой данных программы",
    ),
    "contracts.create": ("Создание договоров", "Новый договор с исполнителем"),
    "contracts.read": ("Просмотр договоров", "Все договоры исполнителей"),
    "contracts.update": ("Изменение договоров", "Данные, срок, руководитель, закрытие договора"),
    "contracts.delete": ("Удаление договоров", "Удаление договора без актов"),
    "acts.create": ("Составление своих актов", "Новый акт по своему договору"),
    "acts.read": ("Просмотр своих актов", "Свои договоры и акты"),
    "acts.update": ("Изменение своих актов", "Строки, приложение, подпись и отправка"),
    "acts.delete": ("Удаление своих черновиков актов", "Удаление неотправленного акта"),
    "act_review.read": ("Просмотр актов исполнителей", "Все акты и их история"),
    "act_review.approve": (
        "Проверка актов исполнителей",
        "Принятие, возврат на доработку и аннулирование акта",
    ),
    "act_signing.approve": (
        "Подписание актов руководителем",
        "Подпись E-IMZO актов по договорам, где он руководитель",
    ),
    "hr_employees.create": ("Добавление сотрудников", "Новый штатный сотрудник или специалист ГПД"),
    "hr_employees.read": ("Просмотр сотрудников", "Список и портфолио сотрудников"),
    "hr_employees.update": ("Изменение сотрудников", "Данные, объективка, обязанности, импорт"),
    "hr_employees.delete": ("Удаление сотрудников", "Удаление карточки сотрудника"),
    "hr_pii.read": ("Просмотр паспортных данных", "Паспорт сотрудника; каждый просмотр в журнале"),
    "hr_pii.update": ("Изменение паспортных данных", "Ввод и изменение паспорта сотрудника"),
    "hr_files.create": ("Загрузка файлов сотрудников", "Дипломы, сертификаты, сканы"),
    "hr_files.read": ("Скачивание файлов сотрудников", "Просмотр и скачивание файлов"),
    "hr_files.delete": ("Удаление файлов сотрудников", "Удаление файла сотрудника"),
    "hr_documents.create": ("Формирование кадровых документов", "Договоры, приказы, табели"),
    "hr_documents.read": ("Просмотр кадровых документов", "Журнал и скачивание документов"),
    "hr_documents.delete": ("Удаление кадровых документов", "Удаление сформированного документа"),
    "hr_templates.create": ("Добавление шаблонов", "Загрузка шаблона Word / Excel"),
    "hr_templates.read": ("Просмотр шаблонов", "Каталог шаблонов документов"),
    "hr_templates.update": ("Изменение шаблонов", "Замена файла и полей шаблона"),
    "hr_templates.delete": ("Удаление шаблонов", "Удаление своего шаблона"),
    "hr_tasks.create": ("Создание поручений", "Новое поручение сотруднику или отделу"),
    "hr_tasks.read": ("Просмотр поручений", "Поручения и дашборд исполнения"),
    "hr_tasks.update": ("Изменение поручений", "Срок, исполнитель, статус, процент"),
    "hr_tasks.delete": ("Удаление поручений", "Удаление поручения"),
    "hr_attendance.read": ("Просмотр табеля", "Посещаемость и табель"),
    "hr_attendance.update": ("Изменение табеля", "Синхронизация с Verifix и ручные правки"),
    "hr_ai.create": ("ИИ-ассистент кадров", "Команды текстом и голосом, генерация по образцу"),
    "hr_settings.read": ("Просмотр справочников кадров", "Отделы, должности, праздники"),
    "hr_settings.update": ("Изменение справочников кадров", "Отделы, должности, праздники"),
    "monitoring.read": (
        "Просмотр мониторинга «Кўмак»",
        "Портфель, оплаты, просрочка и заёмщики из Google Sheets",
    ),
    "yangi_avlod.read": (
        "Просмотр заявок «Yangi avlod»",
        "Заявки «Bizga qo'shiling» с сайта: Ф.И.О., телефон, о себе и о бизнесе",
    ),
    "yangi_avlod.update": (
        "Обработка заявок «Yangi avlod»",
        "Статус заявки и заметка сотрудника",
    ),
    "yangi_avlod.delete": ("Удаление заявок «Yangi avlod»", "Удаление заявки (спам, дубль)"),
    "vacancies.create": ("Создание вакансий", "Новая вакансия: сейчас на 5 дней, позже или черновик"),
    "vacancies.read": ("Просмотр вакансий", "Все вакансии, включая черновики и архив"),
    "vacancies.update": ("Изменение вакансий", "Текст, условия, повторная публикация и архив"),
    "vacancies.delete": ("Удаление вакансий", "Удаление вакансии"),
    "treasury.read": (
        "Просмотр казначейских счетов",
        "Годовой дашборд, выписки и операции по лицевым счетам Фонда",
    ),
    "treasury.create": ("Загрузка выписок казначейства", "Загрузка выгрузок .xlsx / .xlsm по счетам"),
    "treasury.update": ("Изменение казначейских счетов", "Название счёта на дашборде"),
    "treasury.delete": ("Удаление выписок казначейства", "Удаление выписки вместе с операциями"),
    "task_settings.update": (
        "Настройки задач",
        "Рабочий календарь, напоминания, правила задач и отчётов, веса KPI, уведомления",
    ),
    "tasks.create": ("Постановка задач", "Назначать задачи другим сотрудникам"),
    "tasks.read": (
        "Просмотр всех задач и отчётов",
        "Задачи и ежедневные отчёты всех сотрудников, доска команды и KPI",
    ),
    "tasks.update": (
        "Изменение любых задач",
        "Срок, исполнитель, проверяющий любой задачи; комментарии к отчётам",
    ),
    "tasks.delete": ("Удаление задач", "Удаление любой задачи"),
    "tasks.approve": (
        "Оценка задач и отчётов",
        "Оценка 0–100% любой задачи на проверке и оценка ежедневных отчётов",
    ),
    "tasks.reject": (
        "Отказ по задачам (Rahbar qaytardi)",
        "Вернуть задачу с проверки исполнителю с причиной, в том числе от имени руководителя",
    ),
}


class RoleCode(StrEnum):
    SUPER_ADMIN = "SUPER_ADMIN"
    FUND_OPERATOR = "FUND_OPERATOR"
    BANK_EMPLOYEE = "BANK_EMPLOYEE"
    COUNCIL_MEMBER = "COUNCIL_MEMBER"
    MARKETING = "MARKETING"
    CONTRACTOR = "CONTRACTOR"
    HR_MANAGER = "HR_MANAGER"
    HR_OPERATOR = "HR_OPERATOR"
    EMPLOYEE = "EMPLOYEE"
    APPLICANT = "APPLICANT"


HR_MANAGER_PERMISSIONS: list[str] = [code for code in PERMISSIONS if code.startswith("hr_")]
HR_OPERATOR_PERMISSIONS: list[str] = [
    code
    for code in HR_MANAGER_PERMISSIONS
    if not code.startswith(("hr_pii.", "hr_settings.update", "hr_templates.delete"))
    and code
    not in {
        "hr_employees.delete",
        "hr_files.delete",
        "hr_documents.delete",
        "hr_attendance.update",
    }
]

VACANCY_PERMISSIONS: list[str] = [code for code in PERMISSIONS if code.startswith("vacancies.")]

# Системные роли создаются миграцией. code -> (name, description, is_superuser, permissions)
ROLE_PRESETS: dict[str, tuple[str, str, bool, list[str]]] = {
    RoleCode.SUPER_ADMIN: (
        "Super Admin",
        "Управление платформой: пользователи, RBAC, справочники, аудит",
        True,
        [],
    ),
    RoleCode.FUND_OPERATOR: (
        "Оператор Фонда",
        "Повседневные бизнес-процессы Фонда: заявки, Совет, финансирование",
        False,
        [
            "banks.read",
            "products.create",
            "products.read",
            "products.update",
            "products.delete",
            "products.approve",
            "applications.read",
            "applications.update",
            "applications.approve",
            "fund_review.read",
            "fund_review.approve",
            "scoring.read",
            "scoring.update",
            "bank_review.read",
            "allocation.create",
            "allocation.read",
            "allocation.approve",
            "bulletins.create",
            "bulletins.read",
            "bulletins.update",
            "bulletins.delete",
            "bulletins.approve",
            "registry.create",
            "registry.read",
            "registry.update",
            "registry.delete",
            "registry.approve",
            "contracts.create",
            "contracts.read",
            "contracts.update",
            "contracts.delete",
            "act_review.read",
            "act_review.approve",
            # Потолок роли: лично выдаётся только руководителю, который подписывает акты.
            "act_signing.approve",
        ],
    ),
    RoleCode.BANK_EMPLOYEE: (
        "Ответственный сотрудник банка",
        "Только заявки, направленные в его банк",
        False,
        [
            "banks.read",
            "applications.read",
            "bank_review.read",
            "bank_review.update",
            "bank_review.approve",
        ],
    ),
    RoleCode.COUNCIL_MEMBER: (
        "Член Совета",
        "Только заявки, направленные ему",
        False,
        [
            "applications.read",
            "council_review.read",
            "council_review.approve",
        ],
    ),
    RoleCode.MARKETING: (
        "Маркетинг",
        "Контент сайта: новости, события, FAQ, «О нас», члены Совета, руководство, контакты и отзывы",
        False,
        [
            "faq.create",
            "faq.read",
            "faq.update",
            "faq.delete",
            "news.create",
            "news.read",
            "news.update",
            "news.delete",
            "events.create",
            "events.read",
            "events.update",
            "events.delete",
            "about.create",
            "about.read",
            "about.update",
            "about.delete",
            "council_profiles.create",
            "council_profiles.read",
            "council_profiles.update",
            "council_profiles.delete",
            "leadership.create",
            "leadership.read",
            "leadership.update",
            "leadership.delete",
            "contacts.create",
            "contacts.read",
            "contacts.update",
            "contacts.delete",
            "testimonials.create",
            "testimonials.read",
            "testimonials.update",
            "testimonials.delete",
            "yangi_avlod.read",
            "yangi_avlod.update",
            "yangi_avlod.delete",
        ],
    ),
    RoleCode.CONTRACTOR: (
        "Исполнитель",
        "Исполнитель по договору: свои договоры и акты выполненных работ",
        False,
        [
            "acts.create",
            "acts.read",
            "acts.update",
            "acts.delete",
        ],
    ),
    RoleCode.HR_MANAGER: (
        "Кадровик",
        "Кадры: сотрудники, паспортные данные, документы, шаблоны, поручения, табель, ИИ",
        False,
        [*HR_MANAGER_PERMISSIONS, *VACANCY_PERMISSIONS],
    ),
    RoleCode.HR_OPERATOR: (
        "Оператор кадров",
        "Ввод данных сотрудников и формирование документов, без паспортных данных",
        False,
        HR_OPERATOR_PERMISSIONS,
    ),
    RoleCode.EMPLOYEE: (
        "Сотрудник",
        "Личный кабинет staff.yoshlarfondi.uz: свой профиль, поручения, документы, табель",
        False,
        [],
    ),
    RoleCode.APPLICANT: (
        "Заявитель",
        "Только свой профиль и свои заявки",
        False,
        [
            "banks.read",
            "products.read",
            "applications.create",
            "applications.read",
            "applications.update",
            "applications.delete",
        ],
    ),
}
