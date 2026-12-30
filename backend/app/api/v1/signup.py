"""Cadastro com convite e senha (RF-003)."""

from datetime import timedelta
from typing import Any

from fastapi import APIRouter, Depends, Response, status

from app.api.cookies import set_session_cookie
from app.api.deps import ClockDep, DbSession, HasherDep, SettingsDep, signup_rate_limit
from app.api.v1.schemas.signup import EmailCheckRequest, SignupRequest
from app.api.v1.schemas.terms import ErrorResponse
from app.application.accounts.signup import check_signup_email, signup_with_password

router = APIRouter(prefix="/signup", tags=["signup"], dependencies=[Depends(signup_rate_limit)])

_RESPONSES: dict[int | str, dict[str, Any]] = {
    status.HTTP_404_NOT_FOUND: {"model": ErrorResponse, "description": "Invalid invite"},
    status.HTTP_409_CONFLICT: {
        "model": ErrorResponse,
        "description": "Email already has an account",
    },
    status.HTTP_422_UNPROCESSABLE_CONTENT: {"model": ErrorResponse},
    status.HTTP_429_TOO_MANY_REQUESTS: {"description": "Too many attempts"},
}


@router.post("/email-check", status_code=status.HTTP_204_NO_CONTENT, responses=_RESPONSES)
async def check_email(body: EmailCheckRequest, db: DbSession, clock: ClockDep) -> None:
    await check_signup_email(db, clock, invite_token=body.invite_token, email=body.email)


@router.post("", status_code=status.HTTP_204_NO_CONTENT, responses=_RESPONSES)
async def signup(
    body: SignupRequest,
    response: Response,
    db: DbSession,
    hasher: HasherDep,
    clock: ClockDep,
    settings: SettingsDep,
) -> None:
    session = await signup_with_password(
        db,
        hasher,
        clock,
        invite_token=body.invite_token,
        email=body.email,
        password=body.password,
        language=body.language,
        level=body.cefr_level,
        time_zone=body.time_zone,
        ttl=timedelta(days=settings.session_ttl_days),
    )
    set_session_cookie(response, settings, session)
