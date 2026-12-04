"""Токен партнёрского шлюза YIA Portal (client_credentials).

``POST {API}/api/v1/auth/token`` → access_token на 1 час. Токен кэшируется в
процессе и обновляется заранее; после 401 от API вызывающий код сбрасывает его
(``invalidate``) и берёт новый. Общий для E-IMZO и push заявок: у каждого свой
экземпляр (свой client_id / адрес), логика одна.
"""

import asyncio
import logging
import time
from collections.abc import Callable

import httpx

logger = logging.getLogger(__name__)

TOKEN_PATH = "/api/v1/auth/token"
# Токен обновляется заранее, чтобы не истечь посреди запроса.
TOKEN_REFRESH_MARGIN_SECONDS = 60


class YiaTokenError(Exception):
    """Токен не получен. status_code — ответ портала (None — сеть / таймаут)."""

    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


class YiaTokenProvider:
    def __init__(
        self,
        api_url: Callable[[], str],
        client_id: Callable[[], str],
        client_secret: Callable[[], str],
        timeout: Callable[[], float | httpx.Timeout],
        name: str = "YIA",
    ):
        # Настройки читаются при каждом запросе: тесты и перезагрузка .env их меняют.
        self._api_url = api_url
        self._client_id = client_id
        self._client_secret = client_secret
        self._timeout = timeout
        self.name = name
        self._token: str | None = None
        self._expires_at = 0.0
        self._lock: asyncio.Lock | None = None

    def invalidate(self) -> None:
        self._token = None
        self._expires_at = 0.0

    async def get_token(self, transport: httpx.AsyncBaseTransport | None = None) -> str:
        if self._lock is None:
            self._lock = asyncio.Lock()
        async with self._lock:
            if self._token and time.monotonic() < self._expires_at:
                return self._token

            try:
                async with httpx.AsyncClient(
                    timeout=self._timeout(), transport=transport
                ) as client:
                    response = await client.post(
                        f"{self._api_url().rstrip('/')}{TOKEN_PATH}",
                        json={
                            "grant_type": "client_credentials",
                            "client_id": self._client_id(),
                            "client_secret": self._client_secret(),
                        },
                    )
            except httpx.HTTPError as exc:
                logger.warning("%s token request failed: %s", self.name, type(exc).__name__)
                raise YiaTokenError("token request failed") from exc

            if response.status_code != 200:
                # Тело ответа портала не содержит секретов (код ошибки и request_id).
                logger.error(
                    "%s token request rejected (%s): %s",
                    self.name,
                    response.status_code,
                    response.text[:300],
                )
                raise YiaTokenError("client is not authorized", response.status_code)

            try:
                payload = response.json()
                token = payload["access_token"]
                expires_in = int(payload.get("expires_in") or 3600)
            except (ValueError, KeyError, TypeError):
                raise YiaTokenError("malformed token response", response.status_code) from None

            self._token = token
            self._expires_at = time.monotonic() + max(expires_in - TOKEN_REFRESH_MARGIN_SECONDS, 1)
            return token
