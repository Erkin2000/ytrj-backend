import logging
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from scalar_fastapi import OpenAPISource, get_scalar_api_reference

from src.account.apis import identity_api, user_api
from src.act.apis import contract_api, fund_act_api, my_act_api, signing_settings_api
from src.act.apis import verify_api as act_verify_api
from src.admin.admin import setup_admin
from src.application.apis import (
    admin_application_api,
    application_api,
    bank_api,
    bank_stage_api,
    council_api,
    fund_api,
)
from src.auth.apis import auth_api, redirect_api, sso_web_api
from src.bulletin.apis import council_bulletin_api, fund_bulletin_api, verify_api
from src.bulletin.services.scheduler import bulletin_scheduler
from src.common.logging_config import configure_logging
from src.common.responses.handlers import register_exception_handlers
from src.common.responses.validation_handler import validation_exception_handler
from src.common.swagger.i18n import DESCRIPTION_UZ, translate_openapi
from src.common.swagger.openapi import restore_nulls
from src.config import settings
from src.faq.apis import faq_api
from src.hr.apis import hr_api
from src.monitoring.apis import monitoring_api
from src.news.apis import news_api
from src.news.telegram.poller import telegram_poller
from src.product.apis import fund_category_api, fund_product_api, product_api
from src.rbac.apis import permission_api, role_api
from src.registry.apis import public_analytics_api, registry_api
from src.task.apis import task_api
from src.task.scheduler import tasks_scheduler
from src.treasury.apis import treasury_api
from src.vacancy.apis import vacancy_api
from src.website.apis import website_api
from src.yangi_avlod.apis import yangi_avlod_api
from src.yia.apis import yia_api
from src.yia.push import yia_push_worker

DESCRIPTION = """
Backend платформы финансирования **Jamg'arma** (YTRJ-EP).

Модульный монолит на FastAPI. Текущие модули:

- **auth** — вход через YIA Portal (SSO), по паролю и ключом E-IMZO (члены Совета), JWT access/refresh с ротацией, сессии;
- **rbac** — роли и права по модулям (Create / Read / Update / Delete / Approve), серверная проверка;
- **account** — пользователи, статусы, scope (банк), последний вход и сессии;
- **product** — продукты Фонда: названия, банки, сроки приёма, этапы и поля анкеты;
- **application** — заявки по продуктам: черновик → скоринг KATM → Фонд → Совет → банк → завершение;
- **bulletin** — бюллетени Совета: отправка членам Совета, подпись ЭЦП (E-IMZO), проверка по QR.
- **faq** — вопросы и ответы для сайта; ведёт отдел маркетинга (роль MARKETING).
- **news** — новости сайта с фото: публикация сразу или в выбранное время; ведёт маркетинг.
- **vacancy** — вакансии на сайте: 5 дней после публикации, затем архив; ведёт отдел кадров.
- **treasury** — бухгалтерия: выписки казначейства по лицевым счетам и годовой дашборд Фонда.
- **website** — события, «О нас», члены Совета, руководство, контакты (телефон, email) и отзывы на сайте; ведёт маркетинг.
- **act** — договоры исполнителей и акты выполненных работ: подпись E-IMZO исполнителя и руководителя, проверка по QR.
- **hr** — кадры: отделы, должности, сотрудники (штат и ГПД), портфолио, паспорт (шифрование, журнал просмотров), файлы.

Все ответы имеют единый формат `{"success": bool, "message": str, "data": ...}`.
Авторизация: заголовок `Authorization: Bearer <access_token>`.

Язык документации переключается в выпадающем списке слева вверху (Русский / Oʻzbek).
"""

TAGS_METADATA = [
    {
        "name": "Авторизация и аутентификация",
        "description": "YIA Portal SSO, E-IMZO (члены Совета), логин/пароль, refresh, профиль.",
    },
    {
        "name": "Пользователи",
        "description": "Super Admin: профили, роли, scope, блокировка, сессии.",
    },
    {"name": "RBAC: роли", "description": "Каталог ролей и матрица разрешений."},
    {"name": "RBAC: права", "description": "Каталог прав платформы."},
    {"name": "Каталог банков", "description": "Банки-партнёры и правила выбора по типу субъекта."},
    {
        "name": "Продукты: категории (Фонд)",
        "description": "Категории продуктов; продукт относится к одной категории.",
    },
    {
        "name": "Продукты: управление (Фонд)",
        "description": "Продукты, их банки, сроки приёма, этапы и поля анкеты; публикация.",
    },
    {
        "name": "Продукты: каталог заявителя",
        "description": "Опубликованные продукты, по которым сейчас принимаются заявки.",
    },
    {
        "name": "Заявки: кабинет заявителя",
        "description": "Заявка по продукту: ответы на поля этапов, файлы, отправка, отслеживание.",
    },
    {
        "name": "Заявки: рабочее окно Фонда",
        "description": "Поиск, скоринг, отказ или направление в Совет.",
    },
    {
        "name": "Заявки: рабочее окно Совета",
        "description": "Просмотр направленных заявок; решение — подписью бюллетеня.",
    },
    {
        "name": "Заявки: рабочее окно банка",
        "description": "Приём и результат по утверждённым Советом заявкам своего банка.",
    },
    {
        "name": "Заявки: Super Admin",
        "description": "Полное удаление заявки со всеми данными и файлами.",
    },
    {
        "name": "Бюллетени: рабочее окно Фонда",
        "description": "Создание, отправка членам Совета, статус подписания, QR-код, аннулирование.",
    },
    {
        "name": "Бюллетени: рабочее окно Совета",
        "description": "Мои бюллетени, календарь, просмотр и подпись ключом E-IMZO.",
    },
    {
        "name": "Бюллетени: проверка по QR",
        "description": "Публичная проверка документа по QR-коду.",
    },
    {"name": "FAQ: сайт", "description": "Вопросы и ответы, которые показывает сайт."},
    {
        "name": "FAQ: управление (маркетинг)",
        "description": "Ведение вопросов и ответов отделом маркетинга (права faq.*).",
    },
    {"name": "Вакансии: сайт", "description": "Активные вакансии (5 дней) и архив для сайта."},
    {
        "name": "Вакансии: управление",
        "description": "Вакансии Фонда: черновик, отложенная, на сайте 5 дней, архив (права vacancies.*).",
    },
    {
        "name": "Бухгалтерия: казначейские счета",
        "description": (
            "Выписки казначейства по лицевым счетам Фонда, годовой дашборд и операции "
            "(права treasury.*)."
        ),
    },
    {
        "name": "Задачи",
        "description": (
            "Задачи сотрудников: постановка, доска, проверка с оценкой 0–100%, проекты и KPI. "
            "Свои задачи — без особых прав, чужие — права tasks.*."
        ),
    },
    {
        "name": "Задачи: ежедневные отчёты",
        "description": "Ежедневный отчёт о работе: свой отчёт, отчёты команды и кто не написал.",
    },
    {"name": "Уведомления", "description": "Уведомления в админке (колокольчик)."},
    {"name": "Новости: сайт", "description": "Опубликованные новости для сайта."},
    {
        "name": "Новости: управление (маркетинг)",
        "description": "Новости на трёх языках с фото: черновик, отложенная или сразу на сайте.",
    },
    {"name": "События: сайт", "description": "События Фонда для сайта."},
    {"name": "События: управление (маркетинг)", "description": "Ведение событий (права events.*)."},
    {"name": "О нас: сайт", "description": "Разделы страницы «О нас»."},
    {
        "name": "О нас: управление (маркетинг)",
        "description": "Ведение разделов страницы «О нас» (права about.*).",
    },
    {"name": "Члены Совета: сайт", "description": "Карточки членов Совета Фонда на сайте."},
    {
        "name": "Члены Совета: управление (маркетинг)",
        "description": "Карточки членов Совета: фото, Ф.И.О., описание, контакты, место в списке.",
    },
    {"name": "Руководство: сайт", "description": "Карточки руководства Фонда на сайте."},
    {
        "name": "Руководство: управление (маркетинг)",
        "description": "Карточки руководства: фото, Ф.И.О., описание, контакты, место в списке.",
    },
    {"name": "Контакты: сайт", "description": "Контакты организации (телефон, email) для сайта."},
    {
        "name": "Контакты: управление (маркетинг)",
        "description": "Контакты организации на сайте: телефон, email, порядок, показ (права contacts.*).",
    },
    {
        "name": "Реестр проектов и аналитика",
        "description": (
            "Профинансированные проекты по программам (ПҚ-60, ПҚ-400, «Кўмак», инкубация…): "
            "импорт Excel отдела, CRUD, итоги и разрезы (права registry.*)."
        ),
    },
    {
        "name": "Аналитика: сайт",
        "description": "Итоги и разрезы реестра профинансированных проектов для сайта — без токена.",
    },
    {"name": "Отзывы: сайт", "description": "Положительные отзывы пользователей сайта."},
    {
        "name": "Отзывы: управление (маркетинг)",
        "description": "Отзывы: фото, Ф.И.О. и текст на трёх языках, порядок, показ (права testimonials.*).",
    },
    {
        "name": "Кадры (HR)",
        "description": (
            "Отделы, должности, сотрудники (штат и ГПД), портфолио, паспорт (шифрование, журнал "
            "просмотров), файлы сотрудников (права hr_*)."
        ),
    },
    {
        "name": "Мониторинг «Кўмак»",
        "description": (
            "Портфель, оплаты, просрочка, статусы мониторинга и заёмщики проекта «Кўмак» из "
            "Google Sheets (право monitoring.read)."
        ),
    },
]


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Фоновая отправка отложенных бюллетеней в дату отправки, опрос Telegram-канала
    # и очередь push заявок в YIA Portal.
    async with bulletin_scheduler(), telegram_poller(), yia_push_worker(), tasks_scheduler():
        yield


app = FastAPI(
    title=settings.APP_NAME,
    description=DESCRIPTION,
    version=settings.APP_VERSION,
    openapi_tags=TAGS_METADATA,
    docs_url=None,
    redoc_url=None,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
)

register_exception_handlers(app)
app.add_exception_handler(RequestValidationError, validation_exception_handler)


_generate_openapi = app.openapi


def openapi_with_nulls() -> dict:
    """app.openapi(): null-поля в примерах ответов не теряются (см. NULL_MARKER)."""
    if app.openapi_schema is None:
        restore_nulls(_generate_openapi())
    return app.openapi_schema


app.openapi = openapi_with_nulls

_openapi_uz_cache: dict | None = None


def openapi_uz() -> dict:
    """OpenAPI-схема на узбекском: русские строки заменяются по словарю
    src/common/swagger/i18n.py. Считается один раз, как и app.openapi()."""
    global _openapi_uz_cache
    if _openapi_uz_cache is None:
        _openapi_uz_cache = translate_openapi(app.openapi(), description=DESCRIPTION_UZ)
    return _openapi_uz_cache


@app.get("/openapi-uz.json", include_in_schema=False)
async def openapi_uz_json():
    return JSONResponse(openapi_uz())


@app.get("/docs", include_in_schema=False)
async def scalar_html():
    # Два документа в одном Scalar: переключатель языка — в шапке сайдбара.
    return get_scalar_api_reference(
        title=settings.APP_NAME,
        sources=[
            OpenAPISource(title="Русский", slug="ru", url=app.openapi_url, default=True),
            OpenAPISource(title="Oʻzbek", slug="uz", url="/openapi-uz.json"),
        ],
        dark_mode=True,
        hide_client_button=True,
    )


@app.get("/docs/uz", include_in_schema=False)
async def scalar_html_uz():
    """Прямая ссылка на узбекскую версию документации."""
    return get_scalar_api_reference(
        title=settings.APP_NAME,
        sources=[
            OpenAPISource(title="Oʻzbek", slug="uz", url="/openapi-uz.json", default=True),
            OpenAPISource(title="Русский", slug="ru", url=app.openapi_url),
        ],
        dark_mode=True,
        hide_client_button=True,
    )


@app.get("/health", include_in_schema=False)
async def health():
    return {"status": "ok"}


API_PREFIX = settings.API_PREFIX

app.include_router(auth_api.router, prefix=API_PREFIX)
app.include_router(redirect_api.router, prefix=API_PREFIX)
app.include_router(identity_api.router, prefix=API_PREFIX)
app.include_router(user_api.router, prefix=API_PREFIX)
app.include_router(role_api.router, prefix=API_PREFIX)
app.include_router(permission_api.router, prefix=API_PREFIX)
app.include_router(bank_api.router, prefix=API_PREFIX)
app.include_router(fund_category_api.router, prefix=API_PREFIX)
app.include_router(fund_product_api.router, prefix=API_PREFIX)
app.include_router(product_api.router, prefix=API_PREFIX)
app.include_router(application_api.router, prefix=API_PREFIX)
app.include_router(fund_api.router, prefix=API_PREFIX)
app.include_router(council_api.router, prefix=API_PREFIX)
app.include_router(admin_application_api.router, prefix=API_PREFIX)
app.include_router(bank_stage_api.router, prefix=API_PREFIX)
app.include_router(fund_bulletin_api.router, prefix=API_PREFIX)
app.include_router(council_bulletin_api.router, prefix=API_PREFIX)
app.include_router(faq_api.public_router, prefix=API_PREFIX)
app.include_router(faq_api.router, prefix=API_PREFIX)
app.include_router(news_api.public_router, prefix=API_PREFIX)
app.include_router(news_api.router, prefix=API_PREFIX)
for website_router in website_api.ROUTERS:
    app.include_router(website_router, prefix=API_PREFIX)
app.include_router(registry_api.router, prefix=API_PREFIX)
app.include_router(public_analytics_api.router, prefix=API_PREFIX)
app.include_router(verify_api.api_router, prefix=API_PREFIX)
app.include_router(contract_api.router, prefix=API_PREFIX)
app.include_router(contract_api.my_router, prefix=API_PREFIX)
app.include_router(my_act_api.router, prefix=API_PREFIX)
app.include_router(fund_act_api.router, prefix=API_PREFIX)
app.include_router(signing_settings_api.router, prefix=API_PREFIX)
app.include_router(act_verify_api.api_router, prefix=API_PREFIX)
app.include_router(hr_api.router, prefix=API_PREFIX)
app.include_router(monitoring_api.router, prefix=API_PREFIX)
app.include_router(yangi_avlod_api.public_router, prefix=API_PREFIX)
app.include_router(yangi_avlod_api.router, prefix=API_PREFIX)
app.include_router(vacancy_api.public_router, prefix=API_PREFIX)
app.include_router(vacancy_api.router, prefix=API_PREFIX)
app.include_router(treasury_api.router, prefix=API_PREFIX)
app.include_router(task_api.router, prefix=API_PREFIX)
app.include_router(task_api.reports_router, prefix=API_PREFIX)
app.include_router(task_api.notifications_router, prefix=API_PREFIX)
# YIA Portal: list заявок и их файлы по ключу портала (не в /docs, см. YIA_ARIZALAR_API.md).
yia_api.register(app)

# Веб-страницы входа через YIA Portal (вне /api/v1, без OpenAPI)
app.include_router(sso_web_api.router)
# Страница проверки бюллетеня по QR (вне /api/v1, без OpenAPI)
app.include_router(verify_api.web_router)
app.include_router(act_verify_api.web_router)

setup_admin(app)


if __name__ == "__main__":
    configure_logging(level=logging.INFO)
    logging.info("Starting server...")
    uvicorn.run(app, host="127.0.0.1", port=8000)
