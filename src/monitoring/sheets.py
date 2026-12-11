"""Чтение Google Sheets от имени сервисного аккаунта (только чтение).

Токен OAuth получаем сами: JWT, подписанный ключом сервисного аккаунта (RS256), меняем
на access token (https://developers.google.com/identity/protocols/oauth2/service-account).
Отдельная библиотека google-auth не нужна — хватает pyjwt + cryptography + httpx.
Таблица должна быть расшарена на client_email сервисного аккаунта (роль «Читатель»).
"""

import json
import time
from pathlib import Path
from typing import Any

import anyio
import httpx
import jwt

TOKEN_URL = "https://oauth2.googleapis.com/token"
SHEETS_URL = "https://sheets.googleapis.com/v4/spreadsheets"
SCOPE = "https://www.googleapis.com/auth/spreadsheets.readonly"


class SheetsError(Exception):
    """Ключ не найден / не читается, Google отказал или не ответил."""


class GoogleSheetsClient:
    def __init__(self, key_path: Path, timeout: float = 30.0):
        self.key_path = key_path
        self.timeout = timeout
        self._token: str | None = None
        self._token_expires_at = 0.0

    async def _load_key(self) -> dict[str, str]:
        try:
            raw = await anyio.Path(self.key_path).read_text(encoding="utf-8")
            key = json.loads(raw)
            return {k: key[k] for k in ("client_email", "private_key")}
        except FileNotFoundError as exc:
            raise SheetsError(f"Service account key not found: {self.key_path}") from exc
        except (ValueError, KeyError) as exc:
            raise SheetsError("Service account key is not a valid JSON key file") from exc

    async def _access_token(self, client: httpx.AsyncClient) -> str:
        if self._token and time.time() < self._token_expires_at - 60:
            return self._token
        key = await self._load_key()
        now = int(time.time())
        assertion = jwt.encode(
            {
                "iss": key["client_email"],
                "scope": SCOPE,
                "aud": TOKEN_URL,
                "iat": now,
                "exp": now + 3600,
            },
            key["private_key"],
            algorithm="RS256",
        )
        response = await client.post(
            TOKEN_URL,
            data={
                "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                "assertion": assertion,
            },
        )
        if response.status_code != 200:
            raise SheetsError(f"Google token request failed: HTTP {response.status_code}")
        payload = response.json()
        self._token = payload["access_token"]
        self._token_expires_at = now + int(payload.get("expires_in", 3600))
        return self._token

    async def batch_get(
        self, spreadsheet_id: str, ranges: list[str], *, timeout: float | None = None
    ) -> list[list[list[Any]]]:
        """Значения диапазонов (как в ячейках, без форматирования) в порядке `ranges`."""
        try:
            async with httpx.AsyncClient(timeout=timeout or self.timeout) as client:
                token = await self._access_token(client)
                response = await client.get(
                    f"{SHEETS_URL}/{spreadsheet_id}/values:batchGet",
                    headers={"Authorization": f"Bearer {token}"},
                    params={
                        "ranges": ranges,
                        "valueRenderOption": "UNFORMATTED_VALUE",
                        "dateTimeRenderOption": "FORMATTED_STRING",
                    },
                )
        except httpx.HTTPError as exc:
            raise SheetsError(f"Google Sheets is unreachable: {type(exc).__name__}") from exc
        if response.status_code == 401:
            self._token = None
        if response.status_code != 200:
            message = (
                response.json().get("error", {}).get("message", "") if response.content else ""
            )
            raise SheetsError(f"Google Sheets HTTP {response.status_code}: {message}".strip())
        return [item.get("values", []) for item in response.json().get("valueRanges", [])]
