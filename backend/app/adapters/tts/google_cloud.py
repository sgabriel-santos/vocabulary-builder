"""Adapter do Google Cloud Text-to-Speech (REST `v1/text:synthesize`) para o port `TTSProvider`."""

import asyncio
import base64
import time
from pathlib import Path
from typing import Protocol

import httpx
from google.auth import exceptions as auth_exceptions
from google.auth.transport.requests import Request
from google.oauth2 import service_account

from app.ports.tts import TTSConfigError, TTSResult, TTSTransientError

PROVIDER_NAME = "google_cloud_tts"
SYNTHESIZE_URL = "https://texttospeech.googleapis.com/v1/text:synthesize"
MIME_TYPE = "audio/mpeg"
_SCOPES = ("https://www.googleapis.com/auth/cloud-platform",)
_TRANSIENT_STATUS = {408, 429, 500, 502, 503, 504}


class AccessTokenSource(Protocol):
    """Subconjunto de `google.auth.credentials.Credentials` usado aqui."""

    @property
    def valid(self) -> bool: ...

    @property
    def token(self) -> str | None: ...

    def refresh(self, request: Request) -> None: ...


class GoogleCloudTTS:
    def __init__(
        self,
        *,
        credentials_file: Path | None,
        voice: str,
        language_code: str,
        timeout_seconds: float,
        credentials: AccessTokenSource | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._credentials_file = credentials_file
        self._voice = voice
        self._language_code = language_code
        self._credentials = credentials
        self._http = http_client or httpx.AsyncClient(timeout=timeout_seconds)

    @property
    def provider(self) -> str:
        return PROVIDER_NAME

    @property
    def voice(self) -> str:
        return self._voice

    async def synthesize(self, text: str) -> TTSResult:
        start = time.perf_counter()
        token = await self._access_token(start)
        body = {
            "input": {"text": text},
            "voice": {"languageCode": self._language_code, "name": self._voice},
            "audioConfig": {"audioEncoding": "MP3"},
        }
        try:
            response = await self._http.post(
                SYNTHESIZE_URL, json=body, headers={"Authorization": f"Bearer {token}"}
            )
        except httpx.TimeoutException as e:
            raise TTSTransientError("timeout", str(e), latency_ms=_elapsed_ms(start)) from e
        except httpx.TransportError as e:
            raise TTSTransientError(
                "connection_error", str(e), latency_ms=_elapsed_ms(start)
            ) from e
        latency_ms = _elapsed_ms(start)

        if response.status_code != httpx.codes.OK:
            raise _from_status(response, latency_ms)
        audio = _decode_audio(response, latency_ms)
        return TTSResult(
            audio=audio, mime_type=MIME_TYPE, characters=len(text), latency_ms=latency_ms
        )

    async def _access_token(self, start: float) -> str:
        credentials = self._credentials or self._load_credentials()
        if not credentials.valid:
            try:
                # `refresh` é síncrono (requests); fora do event loop.
                await asyncio.to_thread(credentials.refresh, Request())
            except auth_exceptions.TransportError as e:
                raise TTSTransientError(
                    "token_unavailable", str(e), latency_ms=_elapsed_ms(start)
                ) from e
            except auth_exceptions.RefreshError as e:
                raise TTSConfigError(
                    "credentials_refresh_failed", str(e), latency_ms=_elapsed_ms(start)
                ) from e
        if not credentials.token:
            raise TTSConfigError("credentials_refresh_failed", "no access token")
        return credentials.token

    def _load_credentials(self) -> AccessTokenSource:
        path = self._credentials_file
        if path is None or not path.is_file():
            raise TTSConfigError(
                "credentials_missing", "GCP_TTS_CREDENTIALS_FILE is not set or does not exist"
            )
        load = service_account.Credentials.from_service_account_file
        try:
            credentials: AccessTokenSource = load(str(path), scopes=_SCOPES)  # type: ignore[no-untyped-call]
        except (ValueError, OSError) as e:
            raise TTSConfigError("credentials_invalid", str(e)) from e
        self._credentials = credentials
        return credentials


def _from_status(response: httpx.Response, latency_ms: int) -> TTSTransientError | TTSConfigError:
    code = f"http_{response.status_code}"
    message = _error_message(response)
    if response.status_code in _TRANSIENT_STATUS or response.status_code >= 500:
        return TTSTransientError(code, message, latency_ms=latency_ms)
    return TTSConfigError(code, message, latency_ms=latency_ms)


def _error_message(response: httpx.Response) -> str:
    # O corpo de erro do Google não ecoa o texto enviado: só status e mensagem.
    try:
        error = response.json().get("error", {})
        return f"{error.get('status', '')} {error.get('message', '')}".strip()
    except ValueError, AttributeError:
        return response.reason_phrase


def _decode_audio(response: httpx.Response, latency_ms: int) -> bytes:
    try:
        content = response.json().get("audioContent")
        audio = base64.b64decode(content, validate=True) if content else b""
    except (ValueError, AttributeError) as e:
        raise TTSTransientError("invalid_response", str(e), latency_ms=latency_ms) from e
    if not audio:
        raise TTSTransientError("empty_response", "response has no audio", latency_ms=latency_ms)
    return audio


def _elapsed_ms(start: float) -> int:
    return int((time.perf_counter() - start) * 1000)
