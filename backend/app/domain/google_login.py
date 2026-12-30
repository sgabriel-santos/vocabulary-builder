"""Regras do login do Google (RF-019 a RF-021, RN-022, RN-023). Sem I/O."""

import base64
import hashlib
import re
from dataclasses import dataclass
from datetime import timedelta
from enum import StrEnum

FLOW_TTL = timedelta(minutes=10)
IDENTITY_TTL = timedelta(minutes=30)
RETURN_TO_MAX = 512

_INVITE_TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")
_LOGIN_PATH = re.compile(r"/login/?(?:[?#].*)?")


class GoogleOutcome(StrEnum):
    LOGGED_IN = "logged_in"
    SUSPENDED = "suspended"
    LINK = "link"
    SIGNUP = "signup"
    INVITE_INVALID = "invite_invalid"
    NO_INVITE = "no_invite"
    FAILED = "failed"


class PendingStep(StrEnum):
    LINK = "link"
    SIGNUP = "signup"


@dataclass(frozen=True)
class ExistingAccount:
    suspended: bool
    has_google: bool


def decide(
    *, linked: ExistingAccount | None, same_email: ExistingAccount | None, invite_valid: bool | None
) -> GoogleOutcome:
    """`linked`: conta com o mesmo identificador do Google. `invite_valid`: None sem convite."""
    if linked is not None:
        return GoogleOutcome.SUSPENDED if linked.suspended else GoogleOutcome.LOGGED_IN
    if same_email is not None:
        # Ligada a outro Google: a ligação existente não muda.
        return GoogleOutcome.FAILED if same_email.has_google else GoogleOutcome.LINK
    if invite_valid is None:
        return GoogleOutcome.NO_INVITE
    return GoogleOutcome.SIGNUP if invite_valid else GoogleOutcome.INVITE_INVALID


def code_challenge(code_verifier: str) -> str:
    """S256 do PKCE."""
    digest = hashlib.sha256(code_verifier.encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def safe_return_to(path: str | None) -> str | None:
    """Só caminho interno, como `isSafeRedirect` no app; fora da regra, é ignorado."""
    if (
        path is None
        or len(path) > RETURN_TO_MAX
        or not path.startswith("/")
        or path.startswith(("//", "/\\"))
        # O navegador descarta tab e quebra de linha: "/<tab>/host" viraria "//host".
        or not path.isprintable()
        or _LOGIN_PATH.fullmatch(path)
    ):
        return None
    return path


def is_invite_token(value: str) -> bool:
    return _INVITE_TOKEN.fullmatch(value) is not None


def redirect_path(
    outcome: GoogleOutcome, *, invite_token: str | None, return_to: str | None
) -> str:
    """Para onde o app vai depois do retorno. `invite_token` precisa ter passado por
    `is_invite_token`: vem do cookie e entra no endereço."""
    invite = None if invite_token is None else f"/invite/{invite_token}"
    match outcome:
        case GoogleOutcome.LOGGED_IN:
            return return_to or "/"
        case GoogleOutcome.SUSPENDED:
            return "/login?google=suspended"
        case GoogleOutcome.LINK:
            return "/link-google"
        case GoogleOutcome.NO_INVITE:
            return "/login?google=no_invite"
        case GoogleOutcome.SIGNUP if invite:
            return f"{invite}?google=ok&step=2"
        case GoogleOutcome.INVITE_INVALID if invite:
            return invite
        case _:
            return f"{invite}?google=failed" if invite else "/login?google=failed"
