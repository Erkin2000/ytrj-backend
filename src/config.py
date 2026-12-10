from pathlib import Path
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from src.common.urls import normalize_redirect_target

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    APP_NAME: str = "Jamg'arma Platform API"
    APP_VERSION: str = "0.1.0"
    API_PREFIX: str = "/api/v1"

    DEBUG_ERRORS: bool = False

    CORS_ORIGINS: list[str] = ["*"]

    DB_HOST: str
    DB_PORT: int = 5432
    DB_USER: str
    DB_PASS: str
    DB_NAME: str

    @property
    def DB_URL(self) -> str:
        return (
            f"postgresql+asyncpg://"
            f"{self.DB_USER}:{self.DB_PASS}"
            f"@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"
        )

    SUPERUSER: str = "admin"

    JWT_SECRET_KEY: str
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    # Вход Super Admin под пользователем: сколько минут живёт сессия.
    IMPERSONATION_MINUTES: int = 60

    # Секрет cookie-сессии админ-панели (SQLAdmin)
    ADMIN_SESSION_SECRET: str

    MEDIA_PATH: str = "media"
    # Файлы полей анкеты продукта: PHOTO и FILE.
    PHOTO_MAX_SIZE_MB: int = 5
    PHOTO_ALLOWED_TYPES: list[str] = ["image/jpeg", "image/png", "image/webp"]

    DOCUMENT_MAX_SIZE_MB: int = 10
    DOCUMENT_ALLOWED_TYPES: list[str] = [
        "application/pdf",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ]

    SSO_MOCK: bool = True

    SSO_BASE_URL: str
    SSO_CLIENT_ID: str
    SSO_CLIENT_SECRET: str

    SSO_REDIRECT_URI: str

    # Второй сайт входа — admin.yoshlarfondi.uz (GET /auth/sso/authorize?site=admin).
    # Свой клиент портала; пустые ID/секрет — используется основной клиент.
    SSO_CLIENT_ID_ADMIN: str = ""
    SSO_CLIENT_SECRET_ADMIN: str = ""
    SSO_REDIRECT_URI_ADMIN: str = ""
    # Куда /redirect/from-backend пересылает браузер, если вход начат с site=admin.
    SSO_FRONTEND_REDIRECT_URL_ADMIN: str = "/api/auth/one-id/callback"
    # Куда GET /api/v1/redirect/from-backend пересылает браузер (с code/state/error).
    # Абсолютный URL фронтенда или путь на этом же хосте; по умолчанию встроенная страница.
    SSO_FRONTEND_REDIRECT_URL: str = "/api/auth/one-id/callback"

    @field_validator("SSO_FRONTEND_REDIRECT_URL", "SSO_FRONTEND_REDIRECT_URL_ADMIN")
    @classmethod
    def _check_frontend_redirect(cls, value: str, info) -> str:
        return normalize_redirect_target(value or "/api/auth/one-id/callback", info.field_name)

    SSO_TIMEOUT_SECONDS: float = 10.0
    # Сколько живёт подписанный state между authorize и callback.
    SSO_STATE_TTL_SECONDS: int = 600

    # ---------- E-IMZO (ЭЦП) через мост YIA Portal (eimzo_api.md) ----------
    # Член Совета входит и подписывает бюллетени только ключом E-IMZO: фронт открывает
    # EIMZO_BRIDGE_URL во всплывающем окне, получает одноразовый code (60 c) и передаёт
    # его backend, который меняет code на данные сертификата (ПИНФЛ, Ф.И.О., серийный номер).
    # EIMZO_MOCK=True — без внешних вызовов: code вида `mock-<ПИНФЛ>`.
    EIMZO_MOCK: bool = True
    EIMZO_API_URL: str = ""
    EIMZO_BRIDGE_URL: str = "https://e-yoshlar.uz/eimzo-bridge"
    EIMZO_BRIDGE_ORIGIN: str = "https://e-yoshlar.uz"
    EIMZO_CLIENT_ID: str = ""
    EIMZO_CLIENT_SECRET: str = ""
    EIMZO_TIMEOUT_SECONDS: float = 10.0

    # ---------- режим «только логин и пароль» (стенд для тестирования кибербезопасности) ----------
    # True — все роли (включая заявителя и члена Совета) входят по логину и паролю, а
    # подписание бюллетеня и акта подтверждается паролем пользователя вместо ключа E-IMZO
    # (поле `password` вместо `code`). На боевом сервере должно быть False.
    PASSWORD_ONLY_MODE: bool = False

    # ---------- интеграция заявок с YIA Portal (YIA_ARIZALAR_API.md) ----------
    # Push: каждая созданная / изменённая / удалённая заявка отправляется порталу
    # POST {YIA_API_URL}{YIA_APPLICATIONS_PUSH_URL}. Токен — тот же client_credentials
    # партнёрского шлюза, что и у E-IMZO; пустые YIA_* — берутся значения EIMZO_*.
    YIA_API_URL: str = ""
    YIA_CLIENT_ID: str = ""
    YIA_CLIENT_SECRET: str = ""
    # Путь на портале (или абсолютный URL); окончательный адрес портал подтверждает на тесте.
    YIA_APPLICATIONS_PUSH_URL: str = "/api/v1/partner-applications/push"
    # Включается только после подтверждения портала. Выключено — очередь push очищается,
    # чтобы после включения не ушли старые изменения (их портал забирает через list).
    YIA_APPLICATIONS_PUSH_ENABLED: bool = False
    # Фоновая задача очереди push в lifespan (выключается в тестах).
    YIA_PUSH_WORKER_ENABLED: bool = True
    YIA_PUSH_INTERVAL_SECONDS: int = 10
    YIA_PUSH_BATCH_SIZE: int = 20
    YIA_PUSH_CONNECT_TIMEOUT_SECONDS: float = 5.0
    YIA_PUSH_READ_TIMEOUT_SECONDS: float = 15.0
    # List: GET /api/v1/yia/applications — ключ портала (хэш в таблице yia_api_keys)
    # и IP-адреса серверов портала (IP или CIDR через запятую). Пусто — доступ закрыт (403).
    YIA_LIST_ALLOWED_IPS: str = ""
    YIA_LIST_RATE_LIMIT_PER_MINUTE: int = 120
    # Внешний адрес этого API: из него строятся ссылки attachments[].url.
    YIA_PUBLIC_BASE_URL: str = "https://api.yoshlarfondi.uz"

    @property
    def yia_api_url(self) -> str:
        return (self.YIA_API_URL or self.EIMZO_API_URL).rstrip("/")

    @property
    def yia_client_id(self) -> str:
        return self.YIA_CLIENT_ID or self.EIMZO_CLIENT_ID

    @property
    def yia_client_secret(self) -> str:
        return self.YIA_CLIENT_SECRET or self.EIMZO_CLIENT_SECRET

    @property
    def yia_push_url(self) -> str:
        path = self.YIA_APPLICATIONS_PUSH_URL
        if path.startswith(("http://", "https://")):
            return path
        return f"{self.yia_api_url}{path}"

    @property
    def yia_list_allowed_ips(self) -> list[str]:
        return [ip.strip() for ip in self.YIA_LIST_ALLOWED_IPS.split(",") if ip.strip()]

    # ---------- акты выполненных работ (dalolatnoma) ----------
    # Адрес страницы проверки акта по QR: <ACT_VERIFY_BASE_URL>/<public_id>
    # (встроенная страница backend: GET /acts/verify/{public_id}).
    ACT_VERIFY_BASE_URL: str = "https://api.yoshlarfondi.uz/acts/verify"
    # Заказчик в тексте акта и город составления.
    ACT_CUSTOMER_NAME: str = "Yoshlar tadbirkorligini rivojlantirish davlat maqsadli jamg‘armasi"
    ACT_CITY: str = "Toshkent shahri"
    ACT_MAX_ATTACHMENTS: int = 30
    ACT_MAX_ITEMS: int = 60

    # ---------- кадры (HR) ----------
    # Ключ Fernet для шифрования паспортных данных сотрудников в БД (44 символа base64).
    # Сгенерировать: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    # Пустой ключ — паспортные данные нельзя сохранить (API вернёт ошибку конфигурации).
    # Ключ нельзя менять без перешифровки: старые паспорта перестанут читаться.
    HR_ENCRYPTION_KEY: str = ""
    # Файлы сотрудников (дипломы, сертификаты, сканы) и загружаемые Word / Excel.
    HR_FILE_MAX_SIZE_MB: int = 15
    # Защита от zip-бомб в .docx / .xlsx: предел распакованного размера и числа файлов.
    HR_ZIP_MAX_UNCOMPRESSED_MB: int = 100
    HR_ZIP_MAX_ENTRIES: int = 2000

    # ---------- бюллетени Совета ----------
    # Адрес страницы проверки, на который ведёт QR-код: <BULLETIN_VERIFY_BASE_URL>/<public_id>.
    # По умолчанию — встроенная страница backend (GET /bulletins/verify/{public_id}).
    BULLETIN_VERIFY_BASE_URL: str = "https://yoshlarfondi.uz/bulletins/verify"
    # Фоновая публикация отложенных (PENDING) бюллетеней в дату отправки.
    BULLETIN_SCHEDULER_ENABLED: bool = True
    BULLETIN_SCHEDULER_INTERVAL_SECONDS: int = 30
    # Напоминания по задачам и ежедневным отчётам (в тестах выключается).
    TASKS_SCHEDULER_ENABLED: bool = True
    TASKS_SCHEDULER_INTERVAL_SECONDS: int = 600

    # ---------- Telegram-бот: новости из канала ----------
    # Бот — администратор канала; каждый новый пост канала сохраняется в news и сразу
    # публикуется на сайте. Без токена бот выключен.
    TELEGRAM_BOT_TOKEN: str = ""
    # Каналы, из которых берутся новости: id (-100…) или @username через запятую.
    # Посты других каналов игнорируются (их id пишется в лог) — иначе любой, кто добавит
    # бота в свой канал, сможет публиковать новости на сайте.
    TELEGRAM_CHANNELS: str = ""
    TELEGRAM_POLLING_ENABLED: bool = True
    TELEGRAM_API_URL: str = "https://api.telegram.org"
    # HTTP-прокси для запросов к Telegram, если сервер не выходит к api.telegram.org
    # напрямую: http://host:port или http://user:pass@host:port.
    TELEGRAM_PROXY: str = ""

    @property
    def telegram_channels(self) -> set[str]:
        return {c.strip().lower() for c in self.TELEGRAM_CHANNELS.split(",") if c.strip()}

    # ---------- мониторинг «Кўмак» из Google Sheets ----------
    # Ключ JSON сервисного аккаунта Google; таблица расшарена на его client_email (Читатель).
    # Путь относительный — от корня проекта. Ключ не коммитится (secrets/ в .gitignore).
    GOOGLE_SA_KEY_PATH: str = "secrets/google-sa.json"
    GOOGLE_SHEETS_TIMEOUT_SECONDS: float = 30.0
    # Таблица «Komak hisobot tulovlar va monitoring».
    KOMAK_SHEET_ID: str = "1QRRkQI0hqcbpz91RcaFaqgQ90jbmXBYIVlEHjwXs_eY"
    # Сколько секунд держать прочитанные данные в памяти до следующего чтения таблицы.
    MONITORING_CACHE_SECONDS: int = 600

    @property
    def google_sa_key_path(self) -> Path:
        path = Path(self.GOOGLE_SA_KEY_PATH)
        return path if path.is_absolute() else BASE_DIR / path

    # Режим скоринга KATM, пока нет реальной интеграции:
    #   auto_pass       — каждая отправленная заявка проходит скоринг;
    #   auto_fail       — каждая заявка не проходит;
    #   technical_error — имитация сбоя KATM (заявка ждёт повтора).
    SCORING_MODE: Literal["auto_pass", "auto_fail", "technical_error"] = "auto_pass"

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def media_dir(self) -> Path:
        path = Path(self.MEDIA_PATH)
        if not path.is_absolute():
            path = BASE_DIR / path
        return path


settings = Settings()
