"""Cookies da sessão e da ida ao Google."""

from datetime import timedelta

from fastapi import Request, Response

from app.application.auth.dto import LoginResult
from app.core.config import Settings
from app.domain.google_login import is_invite_token

GOOGLE_FLOW_COOKIE = "vocab_google_flow"
_GOOGLE_FLOW_PATH = "/api/v1/auth/google"


def set_session_cookie(response: Response, settings: Settings, session: LoginResult) -> None:
    ttl = timedelta(days=settings.session_ttl_days)
    response.set_cookie(
        key=settings.session_cookie_name,
        value=session.token,
        max_age=int(ttl.total_seconds()),
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="lax",
        path="/",
    )


def set_google_flow_cookie(
    response: Response, settings: Settings, token: str, invite_token: str | None, ttl: timedelta
) -> None:
    """O convite vai junto porque o banco só tem o hash, e o retorno precisa do link."""
    response.set_cookie(
        key=GOOGLE_FLOW_COOKIE,
        value=token if invite_token is None else f"{token}.{invite_token}",
        max_age=int(ttl.total_seconds()),
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="lax",
        path=_GOOGLE_FLOW_PATH,
    )


def delete_google_flow_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        GOOGLE_FLOW_COOKIE,
        path=_GOOGLE_FLOW_PATH,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="lax",
    )


def read_google_flow_cookie(request: Request) -> tuple[str | None, str | None]:
    """Token do fluxo e token do convite; este só se tiver o formato certo."""
    token, _, invite = request.cookies.get(GOOGLE_FLOW_COOKIE, "").partition(".")
    return token or None, invite if is_invite_token(invite) else None
