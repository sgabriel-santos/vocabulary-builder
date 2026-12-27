"""Regras puras do push: validação do registro do aparelho e resultado do envio. Sem I/O."""

import base64
import binascii
import re
from dataclasses import dataclass, field
from datetime import timedelta
from enum import StrEnum
from urllib.parse import urlsplit

# O servidor faz requisições ao endereço informado pelo aparelho: só serviços de push conhecidos.
_PUSH_HOSTS = frozenset({"fcm.googleapis.com"})
_PUSH_HOST_SUFFIXES = (
    ".push.services.mozilla.com",
    ".push.apple.com",
    ".notify.windows.com",
)
ENDPOINT_MAX_LENGTH = 2048
_P256DH_BYTES = 65
_AUTH_BYTES = 16
_URL_CHARS = re.compile(r"[\x21-\x5b\x5d-\x7e]+")  # ASCII visível, sem a barra invertida
_BASE64URL = re.compile(r"[A-Za-z0-9_-]+={0,2}")

_RETRY_DEFAULT = timedelta(seconds=60)
_RETRY_MIN = timedelta(seconds=30)


class InvalidPushTarget(ValueError):
    """A mensagem diz só qual campo falhou: o valor não pode vazar."""


@dataclass(frozen=True)
class PushTarget:
    # `repr=False`: nada do aparelho pode aparecer em log ou exceção.
    endpoint: str = field(repr=False)
    p256dh: str = field(repr=False)
    auth: str = field(repr=False)


class PushOutcome(StrEnum):
    ACCEPTED = "accepted"
    GONE = "gone"  # o registro não vale mais
    RETRY = "retry"  # recusa certa: repetir não duplica
    UNCERTAIN = "uncertain"  # pode ter saído
    REJECTED = "rejected"


@dataclass(frozen=True)
class PushResult:
    outcome: PushOutcome
    status_code: int | None = None
    retry_after: timedelta | None = None
    latency_ms: int = 0


def service_host(endpoint: str) -> str:
    return urlsplit(endpoint).hostname or ""


def _is_push_endpoint(endpoint: str) -> bool:
    if len(endpoint) > ENDPOINT_MAX_LENGTH or not _URL_CHARS.fullmatch(endpoint):
        return False
    try:
        parts = urlsplit(endpoint)
        port = parts.port
    except ValueError:
        return False
    host = parts.hostname or ""
    return (
        parts.scheme == "https"
        and parts.username is None
        and parts.password is None
        and port in (None, 443)
        and (host in _PUSH_HOSTS or host.endswith(_PUSH_HOST_SUFFIXES))
    )


def _decode_key(value: str) -> bytes:
    if not _BASE64URL.fullmatch(value):
        return b""
    raw = value.rstrip("=")
    try:
        return base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))
    except binascii.Error:
        return b""


def validate_push_target(endpoint: str, p256dh: str, auth: str) -> PushTarget:
    if not _is_push_endpoint(endpoint):
        raise InvalidPushTarget("endpoint")
    point = _decode_key(p256dh)
    if len(point) != _P256DH_BYTES or point[0] != 0x04:
        raise InvalidPushTarget("p256dh")
    if len(_decode_key(auth)) != _AUTH_BYTES:
        raise InvalidPushTarget("auth")
    return PushTarget(endpoint, p256dh.rstrip("="), auth.rstrip("="))


def retry_delay(retry_after: timedelta | None) -> timedelta:
    return _RETRY_DEFAULT if retry_after is None else max(retry_after, _RETRY_MIN)
