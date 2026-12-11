import base64
import json
from collections.abc import Callable
from pathlib import Path

import httpx
import pytest
from google.auth import exceptions as auth_exceptions
from google.auth.transport.requests import Request

from app.adapters.tts.google_cloud import SYNTHESIZE_URL, GoogleCloudTTS
from app.ports.tts import TTSConfigError, TTSError, TTSTransientError

VOICE = "en-US-Chirp3-HD-Achird"
MP3 = b"ID3\x04fake-mp3-bytes"


class FakeCredentials:
    """Credencial simulada: token fixo; `refresh` troca o token e conta as chamadas."""

    def __init__(self, *, expired: bool = False, error: Exception | None = None) -> None:
        self._valid = not expired
        self._token: str | None = None if expired else "token-1"
        self._error = error
        self.refreshes = 0

    @property
    def valid(self) -> bool:
        return self._valid

    @property
    def token(self) -> str | None:
        return self._token

    def refresh(self, request: Request) -> None:
        assert isinstance(request, Request)
        self.refreshes += 1
        if self._error is not None:
            raise self._error
        self._valid, self._token = True, f"token-{self.refreshes + 1}"


Handler = Callable[[httpx.Request], httpx.Response]


def _ok(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json={"audioContent": base64.b64encode(MP3).decode()})


def _tts(
    handler: Handler = _ok,
    *,
    credentials: FakeCredentials | None = None,
    credentials_file: Path | None = None,
) -> GoogleCloudTTS:
    return GoogleCloudTTS(
        credentials_file=credentials_file,
        timeout_seconds=30,
        credentials=credentials if credentials is not None else FakeCredentials(),
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )


def _capture() -> tuple[list[httpx.Request], Handler]:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return _ok(request)

    return seen, handler


async def test_sends_text_voice_and_mp3_with_bearer_token() -> None:
    seen, handler = _capture()

    await _tts(handler).synthesize("I gave up smoking.", VOICE)

    (request,) = seen
    assert (request.method, str(request.url)) == ("POST", SYNTHESIZE_URL)
    assert request.headers["Authorization"] == "Bearer token-1"
    assert json.loads(request.content) == {
        "input": {"text": "I gave up smoking."},
        "voice": {"languageCode": "en-US", "name": VOICE},
        "audioConfig": {"audioEncoding": "MP3"},
    }


async def test_success_returns_decoded_audio_and_billed_characters() -> None:
    tts = _tts()

    result = await tts.synthesize("give up", VOICE)

    assert result.audio == MP3
    assert result.mime_type == "audio/mpeg"
    assert result.characters == len("give up")
    assert result.latency_ms >= 0
    assert tts.provider == "google_cloud_tts"


@pytest.mark.parametrize("body", [{}, {"audioContent": ""}, {"audioContent": "not base64!"}])
async def test_response_without_valid_audio_is_transient(body: dict[str, str]) -> None:
    tts = _tts(lambda _: httpx.Response(200, json=body))

    with pytest.raises(TTSTransientError) as exc_info:
        await tts.synthesize("give up", VOICE)

    assert exc_info.value.code in {"empty_response", "invalid_response"}


@pytest.mark.parametrize("status", [408, 429, 500, 502, 503, 504])
async def test_unavailable_or_rate_limited_is_transient(status: int) -> None:
    error = {"error": {"status": "UNAVAILABLE", "message": "try again"}}
    tts = _tts(lambda _: httpx.Response(status, json=error))

    with pytest.raises(TTSTransientError) as exc_info:
        await tts.synthesize("give up", VOICE)

    assert exc_info.value.code == f"http_{status}"
    assert exc_info.value.message == "UNAVAILABLE try again"


@pytest.mark.parametrize("status", [400, 401, 403, 404])
async def test_client_errors_are_config_errors(status: int) -> None:
    tts = _tts(lambda _: httpx.Response(status, text="<html>denied</html>"))

    with pytest.raises(TTSConfigError) as exc_info:
        await tts.synthesize("give up", VOICE)

    assert exc_info.value.code == f"http_{status}"


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (httpx.ReadTimeout("slow"), "timeout"),
        (httpx.ConnectError("refused"), "connection_error"),
    ],
)
async def test_timeout_and_transport_errors_are_transient(error: Exception, code: str) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise error

    with pytest.raises(TTSTransientError) as exc_info:
        await _tts(handler).synthesize("give up", VOICE)

    assert exc_info.value.code == code


async def test_expired_token_is_refreshed_once() -> None:
    seen, handler = _capture()
    credentials = FakeCredentials(expired=True)
    tts = _tts(handler, credentials=credentials)

    await tts.synthesize("give up", VOICE)
    await tts.synthesize("give in", VOICE)

    assert credentials.refreshes == 1
    assert [r.headers["Authorization"] for r in seen] == ["Bearer token-2"] * 2


async def test_valid_token_is_not_refreshed() -> None:
    credentials = FakeCredentials()

    await _tts(credentials=credentials).synthesize("give up", VOICE)

    assert credentials.refreshes == 0


@pytest.mark.parametrize(
    ("error", "kind", "code"),
    [
        (
            auth_exceptions.RefreshError("invalid_grant"),
            TTSConfigError,
            "credentials_refresh_failed",
        ),
        (auth_exceptions.TransportError("dns"), TTSTransientError, "token_unavailable"),
    ],
)
async def test_refresh_failures_are_classified(
    error: Exception, kind: type[TTSError], code: str
) -> None:
    seen, handler = _capture()
    tts = _tts(handler, credentials=FakeCredentials(expired=True, error=error))

    with pytest.raises(kind) as exc_info:
        await tts.synthesize("give up", VOICE)

    assert exc_info.value.code == code
    assert seen == []


@pytest.mark.parametrize("filename", [None, "missing.json"])
async def test_missing_credentials_file_is_config_error(
    tmp_path: Path, filename: str | None
) -> None:
    tts = GoogleCloudTTS(
        credentials_file=tmp_path / filename if filename else None,
        timeout_seconds=30,
    )

    with pytest.raises(TTSConfigError) as exc_info:
        await tts.synthesize("give up", VOICE)

    assert exc_info.value.code == "credentials_missing"


async def test_unreadable_credentials_file_is_config_error(tmp_path: Path) -> None:
    path = tmp_path / "gcp-tts.json"
    path.write_text('{"type": "service_account"}')
    tts = GoogleCloudTTS(credentials_file=path, timeout_seconds=30)

    with pytest.raises(TTSConfigError) as exc_info:
        await tts.synthesize("give up", VOICE)

    assert exc_info.value.code == "credentials_invalid"


async def test_korean_voice_sends_ko_kr_language_code() -> None:
    seen, handler = _capture()

    await _tts(handler).synthesize("포기하다", "ko-KR-Chirp3-HD-Achernar")

    assert json.loads(seen[0].content)["voice"] == {
        "languageCode": "ko-KR",
        "name": "ko-KR-Chirp3-HD-Achernar",
    }
