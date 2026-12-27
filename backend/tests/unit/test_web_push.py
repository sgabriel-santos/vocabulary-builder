"""Adapter Web Push contra um serviço falso (RN-014, RN-015, blueprint §4.2)."""

import asyncio
import base64
import json
import logging
import os
import stat
from datetime import UTC, datetime, timedelta
from pathlib import Path

import http_ece
import httpx
import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
from structlog.testing import capture_logs

from app.adapters.push.web_push import WebPushSender, generate_vapid_keys, vapid_keys_match
from app.cli.__main__ import main
from app.core.config import Settings
from app.core.container import get_push_sender
from app.domain.push import PushOutcome, PushResult, PushTarget
from app.domain.reminder_texts import PushMessage
from tests.fakes.clock import FakeClock

NOW = datetime(2026, 1, 15, 22, tzinfo=UTC)
ENDPOINT = "https://fcm.googleapis.com/fcm/send/device-secret"
MESSAGE = PushMessage("Hora do inglês", "3 cartões para hoje.", "/review")
PRIVATE_KEY, PUBLIC_KEY = generate_vapid_keys()


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _unb64(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


class _Device:
    """O lado do navegador: gera as chaves e decifra o que recebe."""

    def __init__(self) -> None:
        self.private_key = ec.generate_private_key(ec.SECP256R1())
        self.auth = os.urandom(16)
        point = self.private_key.public_key().public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
        )
        self.target = PushTarget(ENDPOINT, _b64(point), _b64(self.auth))

    def decrypt(self, body: bytes) -> bytes:
        plain: bytes = http_ece.decrypt(
            body, private_key=self.private_key, auth_secret=self.auth, version="aes128gcm"
        )
        return plain


def _sender(handler: httpx.MockTransport, timeout_seconds: float = 1) -> WebPushSender:
    return WebPushSender(
        private_key=PRIVATE_KEY,
        subject="https://localhost",
        clock=FakeClock(NOW),
        timeout_seconds=timeout_seconds,
        http_client=httpx.AsyncClient(transport=handler),
    )


async def _send(response: httpx.Response | Exception) -> PushResult:
    def handler(request: httpx.Request) -> httpx.Response:
        if isinstance(response, Exception):
            raise response
        return response

    return await _sender(httpx.MockTransport(handler)).send(_Device().target, MESSAGE, 60)


async def test_sends_encrypted_and_signed_request() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(201)

    device = _Device()
    result = await _sender(httpx.MockTransport(handler)).send(device.target, MESSAGE, 5400)

    assert (result.outcome, result.status_code) == (PushOutcome.ACCEPTED, 201)
    (request,) = requests
    assert str(request.url) == ENDPOINT
    assert request.headers["TTL"] == "5400"
    assert request.headers["Urgency"] == "high"
    assert request.headers["Topic"] == "reminder"
    assert request.headers["Content-Encoding"] == "aes128gcm"
    assert request.headers["Content-Type"] == "application/octet-stream"
    assert json.loads(device.decrypt(request.content)) == {
        "title": MESSAGE.title,
        "body": MESSAGE.body,
        "url": MESSAGE.url,
    }

    scheme, params = request.headers["Authorization"].split(" ", 1)
    assert scheme == "vapid"
    values = dict(part.strip().split("=", 1) for part in params.split(","))
    assert values["k"] == PUBLIC_KEY
    header, payload, signature = values["t"].split(".")
    raw = _unb64(signature)
    ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), _unb64(PUBLIC_KEY)).verify(
        encode_dss_signature(int.from_bytes(raw[:32]), int.from_bytes(raw[32:])),
        f"{header}.{payload}".encode(),
        ec.ECDSA(hashes.SHA256()),
    )
    assert json.loads(_unb64(payload)) == {
        "sub": "https://localhost",
        "aud": "https://fcm.googleapis.com",
        "exp": int(NOW.timestamp()) + 12 * 60 * 60,
    }


@pytest.mark.parametrize(
    ("response", "outcome"),
    [
        (httpx.Response(200), PushOutcome.ACCEPTED),
        (httpx.Response(404), PushOutcome.GONE),
        (httpx.Response(410), PushOutcome.GONE),
        (httpx.Response(429), PushOutcome.RETRY),
        (httpx.Response(503), PushOutcome.RETRY),
        (httpx.ConnectError("x"), PushOutcome.RETRY),
        (httpx.ConnectTimeout("x"), PushOutcome.RETRY),
        (httpx.ReadTimeout("x"), PushOutcome.UNCERTAIN),
        (httpx.WriteTimeout("x"), PushOutcome.UNCERTAIN),
        (httpx.RemoteProtocolError("x"), PushOutcome.UNCERTAIN),
        (httpx.Response(500), PushOutcome.UNCERTAIN),
        (httpx.Response(502), PushOutcome.UNCERTAIN),
        (httpx.Response(400), PushOutcome.REJECTED),
        (httpx.Response(403), PushOutcome.REJECTED),
    ],
)
async def test_result_table(response: httpx.Response | Exception, outcome: PushOutcome) -> None:
    assert (await _send(response)).outcome is outcome


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("120", timedelta(seconds=120)),
        ("Thu, 15 Jan 2026 22:05:00 GMT", timedelta(minutes=5)),
        ("amanha", None),
        ("9" * 30, None),
        ("", None),
    ],
)
async def test_retry_after(header: str, expected: timedelta | None) -> None:
    result = await _send(httpx.Response(429, headers={"Retry-After": header}))
    assert result.retry_after == expected


async def test_timeout_covers_the_whole_send() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(5)
        return httpx.Response(201)

    sender = _sender(httpx.MockTransport(handler), timeout_seconds=0.05)
    result = await sender.send(_Device().target, MESSAGE, 60)

    assert result.outcome is PushOutcome.UNCERTAIN
    assert result.latency_ms is not None and result.latency_ms < 2_000


async def test_redirect_is_not_followed() -> None:
    urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        urls.append(str(request.url))
        return httpx.Response(307, headers={"Location": "https://evil.example.com/"})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=True)
    sender = WebPushSender(
        private_key=PRIVATE_KEY,
        subject="https://localhost",
        clock=FakeClock(NOW),
        timeout_seconds=1,
        http_client=client,
    )
    result = await sender.send(_Device().target, MESSAGE, 60)

    assert result.outcome is PushOutcome.REJECTED
    assert urls == [ENDPOINT]


async def test_device_key_that_cannot_encrypt_is_gone() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("nada deve sair")

    target = PushTarget(ENDPOINT, _b64(b"\x04" + b"\x00" * 64), _b64(b"a" * 16))
    result = await _sender(httpx.MockTransport(handler)).send(target, MESSAGE, 60)

    assert result.outcome is PushOutcome.GONE


async def test_endpoint_never_reaches_the_logs(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    with capture_logs() as logs:
        await _send(httpx.Response(201))
        await _send(httpx.ReadTimeout(f"timeout on {ENDPOINT}"))

    assert "device-secret" not in caplog.text + str(logs)


def test_key_pair_check() -> None:
    other_private, other_public = generate_vapid_keys()
    assert (len(PRIVATE_KEY), len(PUBLIC_KEY)) == (43, 87)
    assert vapid_keys_match(PRIVATE_KEY, PUBLIC_KEY)
    assert not vapid_keys_match(PRIVATE_KEY, other_public)
    assert not vapid_keys_match(other_private, PUBLIC_KEY)
    assert not vapid_keys_match("não é chave", PUBLIC_KEY)


@pytest.mark.parametrize(
    ("private_key", "public_key", "configured"),
    [("", "", False), (PRIVATE_KEY, "", False), ("", PUBLIC_KEY, False), ("x", "y", True)],
)
def test_sender_needs_both_keys(private_key: str, public_key: str, configured: bool) -> None:
    settings = Settings(vapid_private_key=private_key, vapid_public_key=public_key)
    assert (get_push_sender(settings) is not None) is configured


def test_cli_writes_private_key_and_prints_only_the_public_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "vapid_private_key"

    assert main(["generate-vapid-keys", "--out", str(out)]) == 0

    private_key = out.read_text()
    printed = capsys.readouterr()
    public_key = printed.out.strip().removeprefix("VAPID_PUBLIC_KEY=")
    assert vapid_keys_match(private_key, public_key)
    assert private_key not in printed.out + printed.err
    assert stat.S_IMODE(out.stat().st_mode) == 0o600

    assert main(["generate-vapid-keys", "--out", str(out)]) == 1
    assert out.read_text() == private_key
