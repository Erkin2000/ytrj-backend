"""Push заявок в YIA Portal (раздел 3 спецификации).

Очередь ``yia_application_push_queue`` заполняет триггер БД: строка появляется (или
обновляется) в той же транзакции, что и изменение заявки, — значит, только после
commit, и запрос пользователя отправку не ждёт. Фоновая задача в lifespan забирает
строки с арендой (``locked_until``) и SKIP LOCKED, поэтому несколько процессов
uvicorn не отправят одну заявку одновременно, а транзакции пользователей не ждут
HTTP-запросов к порталу.

Отправляется всегда полный текущий объект заявки (serialize_application) или
надгробие удалённой. Повторы: 1 мин, 5 мин, 15 мин, 1 час, затем каждый час — до 24
часов с первой ошибки, после чего строка помечается «не отправлено» (failed_at).
400 и 403 — без повторов; 401 — новый токен и один немедленный повтор; 429 — пауза
Retry-After. В лог пишутся только id заявки, HTTP-статус и request_id — без тела.

YIA_APPLICATIONS_PUSH_ENABLED=false — очередь очищается: после включения уйдут только
новые изменения, всё прежнее портал забирает через list.
"""

import asyncio
import contextlib
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import text

from src.common.yia_gateway import YiaTokenError, YiaTokenProvider
from src.config import settings
from src.database import async_session_maker
from src.yia.repository import YiaApplicationRepository

logger = logging.getLogger(__name__)

# Пауза после n-й неудачной попытки (n = 1, 2, …): дальше — каждый час.
RETRY_DELAYS = [timedelta(minutes=1), timedelta(minutes=5), timedelta(minutes=15)]
HOURLY = timedelta(hours=1)
GIVE_UP_AFTER = timedelta(hours=24)
LEASE = timedelta(minutes=2)


def retry_delay(attempts: int) -> timedelta:
    return RETRY_DELAYS[attempts - 1] if 1 <= attempts <= len(RETRY_DELAYS) else HOURLY


def _timeout() -> httpx.Timeout:
    return httpx.Timeout(
        settings.YIA_PUSH_READ_TIMEOUT_SECONDS, connect=settings.YIA_PUSH_CONNECT_TIMEOUT_SECONDS
    )


token_provider = YiaTokenProvider(
    api_url=lambda: settings.yia_api_url,
    client_id=lambda: settings.yia_client_id,
    client_secret=lambda: settings.yia_client_secret,
    timeout=_timeout,
    name="YIA push",
)


@dataclass
class PushResult:
    outcome: str  # "ok" | "retry" | "stop"
    http_status: int | None = None
    request_id: str | None = None
    error: str | None = None
    retry_after: int | None = None


class YiaPushClient:
    def __init__(self, transport: httpx.AsyncBaseTransport | None = None):
        # transport — для тестов (httpx.MockTransport).
        self.transport = transport

    async def _post(self, payload: dict, token: str) -> httpx.Response:
        async with httpx.AsyncClient(timeout=_timeout(), transport=self.transport) as client:
            return await client.post(
                settings.yia_push_url,
                json=payload,
                headers={"Authorization": f"Bearer {token}"},
            )

    async def push(self, payload: dict) -> PushResult:
        try:
            response = await self._post(payload, await token_provider.get_token(self.transport))
            if response.status_code == 401:
                # Токен истёк или отозван: новый токен и один немедленный повтор.
                token_provider.invalidate()
                response = await self._post(payload, await token_provider.get_token(self.transport))
        except YiaTokenError as exc:
            return PushResult("retry", exc.status_code, error=f"token: {exc}")
        except httpx.TimeoutException:
            return PushResult("retry", error="timeout")
        except httpx.HTTPError as exc:
            return PushResult("retry", error=f"network: {type(exc).__name__}")
        return classify(response)


def _error_info(response: httpx.Response) -> tuple[str | None, str | None]:
    """(request_id, краткая ошибка) из ответа портала — без данных заявки."""
    try:
        body = response.json()
    except ValueError:
        body = {}
    body = body if isinstance(body, dict) else {}
    request_id = response.headers.get("X-Request-ID") or body.get("request_id")
    error = body.get("error") if isinstance(body.get("error"), dict) else {}
    parts = [str(error.get("code") or "")]
    if error.get("details"):
        # details валидации — имена полей и правила, а не значения.
        parts.append(str(error.get("details"))[:500])
    return (str(request_id) if request_id else None), " ".join(p for p in parts if p) or None


def classify(response: httpx.Response) -> PushResult:
    status = response.status_code
    request_id, error = _error_info(response)
    if 200 <= status < 300:
        return PushResult("ok", status, request_id)
    if status in (400, 403):
        return PushResult("stop", status, request_id, error)
    if status == 429:
        try:
            retry_after = max(int(response.headers.get("Retry-After", "60")), 1)
        except ValueError:
            retry_after = 60
        return PushResult("retry", status, request_id, error, retry_after)
    # 401 после повтора, 5xx и прочее — повтор по расписанию.
    return PushResult("retry", status, request_id, error)


# ---------- очередь ----------

_CLAIM = text(
    """
    UPDATE yia_application_push_queue
    SET locked_until = :lease_until
    WHERE application_id = (
        SELECT application_id FROM yia_application_push_queue
        WHERE failed_at IS NULL
          AND next_attempt_at <= :now
          AND (locked_until IS NULL OR locked_until < :now)
        ORDER BY next_attempt_at, application_id
        LIMIT 1
        FOR UPDATE SKIP LOCKED
    )
    RETURNING application_id, version, attempts, first_failure_at
    """
)

_DONE = text(
    "DELETE FROM yia_application_push_queue WHERE application_id = :id AND version = :version"
)

_RETRY = text(
    """
    UPDATE yia_application_push_queue
    SET attempts = :attempts, first_failure_at = :first_failure_at,
        next_attempt_at = :next_attempt_at, failed_at = :failed_at,
        last_http_status = :http_status, last_request_id = :request_id, last_error = :error
    WHERE application_id = :id AND version = :version
    """
)

_UNLOCK = text(
    "UPDATE yia_application_push_queue SET locked_until = NULL WHERE application_id = :id"
)

ENQUEUE = text(
    """
    INSERT INTO yia_application_push_queue (application_id, version, enqueued_at, next_attempt_at)
    VALUES (:id, 1, clock_timestamp(), clock_timestamp())
    ON CONFLICT (application_id) DO UPDATE
    SET version = yia_application_push_queue.version + 1,
        enqueued_at = EXCLUDED.enqueued_at, next_attempt_at = EXCLUDED.next_attempt_at,
        attempts = 0, first_failure_at = NULL, failed_at = NULL
    """
)


async def process_one(
    client: YiaPushClient, session_factory=async_session_maker, now: datetime | None = None
) -> bool:
    """Отправляет одну готовую строку очереди. False — отправлять нечего."""
    now = now or datetime.now(UTC)
    async with session_factory() as session:
        row = (
            await session.execute(_CLAIM, {"now": now, "lease_until": now + LEASE})
        ).one_or_none()
        await session.commit()
    if row is None:
        return False
    application_id, version, attempts, first_failure_at = row

    try:
        async with session_factory() as session:
            payload = await YiaApplicationRepository(session).get_payload(application_id)
        if payload is None:
            result = PushResult("ok", error="application not found")
        else:
            result = await client.push(payload)
    except Exception:  # noqa: BLE001 — сбой сериализации / БД: повтор по расписанию
        logger.exception("YIA push failed to prepare application %s", application_id)
        result = PushResult("retry", error="internal error")

    finished = datetime.now(UTC)
    async with session_factory() as session:
        params = {"id": application_id, "version": version}
        if result.outcome == "ok":
            await session.execute(_DONE, params)
        else:
            attempts += 1
            first_failure_at = first_failure_at or finished
            failed_at = None
            if result.outcome == "stop" or finished - first_failure_at >= GIVE_UP_AFTER:
                failed_at = finished
            delay = (
                timedelta(seconds=result.retry_after)
                if result.retry_after
                else retry_delay(attempts)
            )
            await session.execute(
                _RETRY,
                {
                    **params,
                    "attempts": attempts,
                    "first_failure_at": first_failure_at,
                    "next_attempt_at": finished + delay,
                    "failed_at": failed_at,
                    "http_status": result.http_status,
                    "request_id": result.request_id,
                    "error": (result.error or "")[:1000] or None,
                },
            )
        await session.execute(_UNLOCK, {"id": application_id})
        await session.commit()

    log = logger.info if result.outcome == "ok" else logger.warning
    log(
        "YIA push application=%s outcome=%s status=%s request_id=%s attempts=%s%s",
        application_id,
        result.outcome,
        result.http_status,
        result.request_id,
        attempts,
        f" error={result.error}" if result.outcome != "ok" and result.error else "",
    )
    if result.outcome == "stop":
        logger.error(
            "YIA push stopped for application=%s (HTTP %s, request_id=%s): fix and re-enqueue",
            application_id,
            result.http_status,
            result.request_id,
        )
    return True


async def purge_queue(session_factory=async_session_maker) -> None:
    async with session_factory() as session:
        await session.execute(text("DELETE FROM yia_application_push_queue"))
        await session.commit()


async def run_once(client: YiaPushClient, session_factory=async_session_maker) -> int:
    if not settings.YIA_APPLICATIONS_PUSH_ENABLED:
        await purge_queue(session_factory)
        return 0
    sent = 0
    for _ in range(max(settings.YIA_PUSH_BATCH_SIZE, 1)):
        if not await process_one(client, session_factory):
            break
        sent += 1
    return sent


async def run_worker() -> None:
    client = YiaPushClient()
    interval = max(settings.YIA_PUSH_INTERVAL_SECONDS, 1)
    while True:
        try:
            await run_once(client)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 — задача не должна умирать из-за одного сбоя
            logger.exception("YIA push queue processing failed")
        await asyncio.sleep(interval)


@contextlib.asynccontextmanager
async def yia_push_worker():
    task = asyncio.create_task(run_worker()) if settings.YIA_PUSH_WORKER_ENABLED else None
    try:
        yield
    finally:
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
