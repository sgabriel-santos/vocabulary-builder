"""Adapter de Web Push (RFC 8030/8291/8292) para o port `PushSender`.

`pywebpush` só cifra e `py-vapid` só assina; o envio é nosso, com `httpx`.
"""

import asyncio
import json
import logging
import time
from dataclasses import asdict
from datetime import timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit

import httpx
from cryptography.hazmat.primitives import serialization
from py_vapid import Vapid02
from py_vapid.utils import b64urlencode
from pywebpush import WebPusher, WebPushException

from app.domain.push import PushOutcome, PushResult, PushTarget
from app.domain.reminder_texts import PushMessage
from app.ports.clock import Clock

_VAPID_TOKEN_SECONDS = 12 * 60 * 60

# Em INFO o httpx loga a URL inteira, que aqui é o endereço do aparelho.
logging.getLogger("httpx").setLevel(logging.WARNING)


class WebPushSender:
    def __init__(
        self,
        *,
        private_key: str,
        subject: str,
        clock: Clock,
        timeout_seconds: float,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._private_key = private_key
        self._subject = subject
        self._clock = clock
        self._timeout_seconds = timeout_seconds
        # Conectar tem metade do prazo total: assim a falha ao conectar aparece como tal,
        # e pode ser repetida, em vez de virar um envio incerto.
        self._http = http_client or httpx.AsyncClient(
            timeout=httpx.Timeout(
                timeout_seconds, connect=timeout_seconds / 2, pool=timeout_seconds / 2
            )
        )

    async def send(self, target: PushTarget, message: PushMessage, ttl_seconds: int) -> PushResult:
        try:
            body = _encrypt(target, message)
        except ValueError, TypeError, WebPushException:
            # A chave do aparelho não cifra: o registro nunca vai funcionar.
            return PushResult(PushOutcome.GONE)
        start = time.perf_counter()
        try:
            headers = {
                "TTL": str(ttl_seconds),
                "Urgency": "high",
                "Topic": "reminder",
                "Content-Encoding": "aes128gcm",
                "Content-Type": "application/octet-stream",
                "Authorization": self._authorization(target.endpoint),
            }
        except Exception:
            # Chave do servidor inválida: nada saiu e o aparelho não tem culpa.
            return PushResult(PushOutcome.REJECTED)
        try:
            # O tempo limite do httpx vale por fase; este, para o envio inteiro.
            async with asyncio.timeout(self._timeout_seconds):
                response = await self._http.post(
                    target.endpoint, content=body, headers=headers, follow_redirects=False
                )
        except httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout:
            return PushResult(PushOutcome.RETRY, latency_ms=_elapsed_ms(start))
        except Exception:
            return PushResult(PushOutcome.UNCERTAIN, latency_ms=_elapsed_ms(start))
        return PushResult(
            _outcome(response.status_code),
            status_code=response.status_code,
            retry_after=self._retry_after(response),
            latency_ms=_elapsed_ms(start),
        )

    def _authorization(self, endpoint: str) -> str:
        parts = urlsplit(endpoint)
        claims = {
            "sub": self._subject,
            "aud": f"{parts.scheme}://{parts.hostname}",
            "exp": int(self._clock.now().timestamp()) + _VAPID_TOKEN_SECONDS,
        }
        header: str = Vapid02.from_string(self._private_key).sign(claims)["Authorization"]
        return header

    def _retry_after(self, response: httpx.Response) -> timedelta | None:
        value = response.headers.get("Retry-After", "").strip()
        try:
            if value.isdigit():
                return timedelta(seconds=int(value))
            return parsedate_to_datetime(value) - self._clock.now()
        # Inválido, sem fuso (`TypeError` na subtração) ou grande demais.
        except ValueError, TypeError, OverflowError:
            return None


def _encrypt(target: PushTarget, message: PushMessage) -> bytes:
    subscription = {
        "endpoint": target.endpoint,
        "keys": {"p256dh": target.p256dh, "auth": target.auth},
    }
    data = json.dumps(asdict(message), ensure_ascii=False).encode()
    body: bytes = WebPusher(subscription).encode(data, "aes128gcm")["body"]
    return body


def _outcome(status: int) -> PushOutcome:
    if 200 <= status < 300:
        return PushOutcome.ACCEPTED
    if status in (404, 410):
        return PushOutcome.GONE
    if status in (429, 503):
        return PushOutcome.RETRY
    if status >= 500:
        return PushOutcome.UNCERTAIN
    return PushOutcome.REJECTED


def _public_key(vapid: Vapid02) -> str:
    point = vapid.public_key.public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    encoded: str = b64urlencode(point)
    return encoded


def generate_vapid_keys() -> tuple[str, str]:
    """(privada, pública) em base64url sem `=`."""
    vapid = Vapid02()
    vapid.generate_keys()
    value = vapid.private_key.private_numbers().private_value
    return b64urlencode(value.to_bytes(32, "big")), _public_key(vapid)


def vapid_keys_match(private_key: str, public_key: str) -> bool:
    try:
        return _public_key(Vapid02.from_string(private_key)) == public_key.rstrip("=")
    except Exception:
        return False


def _elapsed_ms(start: float) -> int:
    return int((time.perf_counter() - start) * 1000)
