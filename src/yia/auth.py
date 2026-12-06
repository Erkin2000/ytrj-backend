"""Доступ YIA Portal к list и файлам заявок (раздел 4.1 спецификации).

- ключ: ``Authorization: Bearer <ключ>``; в БД (yia_api_keys) только SHA-256;
  ключи выдаёт и отзывает CLI ``python -m src.yia.cli``;
- IP: только адреса из YIA_LIST_ALLOWED_IPS (пусто — закрыто для всех);
- лимит: YIA_LIST_RATE_LIMIT_PER_MINUTE запросов в минуту на ключ (в процессе).

Неверный / отсутствующий ключ — 401, чужой IP — 403, превышение лимита — 429.
"""

import hashlib
import ipaddress
import secrets
import time
from collections import deque
from datetime import UTC, datetime

from fastapi import Request
from sqlalchemy import or_, select, update

from src.config import settings
from src.yia.models import YiaApiKeyORM

KEY_PREFIX = "yfk_"
_WINDOW_SECONDS = 60.0


class YiaError(Exception):
    """Ошибка интеграционного API: ``{"success": false, "request_id", "error": {code, message}}``."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        headers: dict[str, str] | None = None,
    ):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.headers = headers or {}


def generate_key() -> str:
    # 32 случайных байта (256 бит).
    return KEY_PREFIX + secrets.token_urlsafe(32)


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def client_ip_allowed(host: str | None) -> bool:
    if not host:
        return False
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    for entry in settings.yia_list_allowed_ips:
        try:
            if address in ipaddress.ip_network(entry, strict=False):
                return True
        except ValueError:
            continue
    return False


class RateLimiter:
    def __init__(self) -> None:
        self._hits: dict[int, deque[float]] = {}

    def check(self, key_id: int, limit: int) -> int | None:
        """None — запрос разрешён; иначе через сколько секунд можно повторить."""
        now = time.monotonic()
        hits = self._hits.setdefault(key_id, deque())
        while hits and now - hits[0] >= _WINDOW_SECONDS:
            hits.popleft()
        if len(hits) >= limit:
            return max(int(_WINDOW_SECONDS - (now - hits[0])) + 1, 1)
        hits.append(now)
        return None


rate_limiter = RateLimiter()


def _bearer(request: Request) -> str | None:
    header = request.headers.get("authorization") or ""
    scheme, _, value = header.partition(" ")
    if scheme.lower() != "bearer" or not value.strip():
        return None
    return value.strip()


def client_ip(request: Request) -> str | None:
    """IP клиента для проверки allowlist.

    uvicorn запущен с ``--forwarded-allow-ips=*`` и берёт в request.client самый левый
    адрес X-Forwarded-For — его задаёт сам клиент, поэтому он подделывается. nginx
    (api.yoshlarfondi.conf) перезаписывает X-Real-IP адресом TCP-соединения — ему и
    верим; порт API при этом открыт только на 127.0.0.1 (docker-compose.yml), так что
    обойти nginx и подставить заголовок нельзя. Без nginx (тесты, локально) — peer.
    """
    real_ip = (request.headers.get("x-real-ip") or "").strip()
    if real_ip:
        return real_ip
    return request.client.host if request.client else None


async def authenticate(request: Request, session) -> YiaApiKeyORM:
    """Проверяет IP, ключ и лимит. Бросает YiaError (403 / 401 / 429)."""
    if not client_ip_allowed(client_ip(request)):
        raise YiaError(403, "ip_not_allowed", "Requests from this IP address are not allowed.")

    key = _bearer(request)
    if key is None:
        raise YiaError(401, "invalid_token", "API key is missing.")

    now = datetime.now(UTC)
    api_key = await session.scalar(
        select(YiaApiKeyORM).where(
            YiaApiKeyORM.key_hash == hash_key(key),
            or_(YiaApiKeyORM.expires_at.is_(None), YiaApiKeyORM.expires_at > now),
        )
    )
    if api_key is None:
        raise YiaError(401, "invalid_token", "API key is invalid or expired.")

    retry_after = rate_limiter.check(api_key.id, max(settings.YIA_LIST_RATE_LIMIT_PER_MINUTE, 1))
    if retry_after is not None:
        raise YiaError(
            429, "rate_limited", "Too many requests.", headers={"Retry-After": str(retry_after)}
        )

    await session.execute(
        update(YiaApiKeyORM).where(YiaApiKeyORM.id == api_key.id).values(last_used_at=now)
    )
    await session.commit()
    return api_key
