"""Login do Google: ida, retorno, ligação e cadastro (RF-019 a RF-021)."""

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import RedirectResponse

from app.api.cookies import (
    delete_google_flow_cookie,
    read_google_flow_cookie,
    set_google_flow_cookie,
    set_session_cookie,
)
from app.api.deps import (
    ClockDep,
    DbSession,
    GoogleIdentityDep,
    HasherDep,
    SettingsDep,
    login_rate_limit,
    signup_rate_limit,
)
from app.api.v1.schemas.signup import (
    AuthOptionsResponse,
    GoogleLinkRequest,
    GooglePendingResponse,
    GoogleSignupRequest,
    GoogleStartRequest,
    GoogleStartResponse,
)
from app.api.v1.schemas.terms import ErrorResponse
from app.application.auth import google as google_uc
from app.application.auth.errors import GoogleUnavailable, InvalidCredentials
from app.domain.google_login import FLOW_TTL, IDENTITY_TTL, GoogleOutcome, redirect_path

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/options")
async def options(provider: GoogleIdentityDep) -> AuthOptionsResponse:
    return AuthOptionsResponse(google=provider is not None)


@router.post(
    "/google/start",
    dependencies=[Depends(signup_rate_limit)],
    responses={
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse, "description": "Invalid invite"},
        status.HTTP_429_TOO_MANY_REQUESTS: {"description": "Too many attempts"},
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": ErrorResponse,
            "description": "Google login is not configured",
        },
    },
)
async def start_google(
    body: GoogleStartRequest,
    response: Response,
    db: DbSession,
    clock: ClockDep,
    settings: SettingsDep,
    provider: GoogleIdentityDep,
) -> GoogleStartResponse:
    if provider is None:
        raise GoogleUnavailable
    flow = await google_uc.start_google_login(
        db, clock, provider, invite_token=body.invite_token, return_to=body.return_to
    )
    set_google_flow_cookie(response, settings, flow.token, body.invite_token, FLOW_TTL)
    return GoogleStartResponse(authorization_url=flow.authorization_url)


@router.get(
    "/google/callback",
    status_code=status.HTTP_303_SEE_OTHER,
    response_class=RedirectResponse,
)
async def google_callback(
    request: Request,
    db: DbSession,
    clock: ClockDep,
    settings: SettingsDep,
    provider: GoogleIdentityDep,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> RedirectResponse:
    """É o navegador que abre: qualquer falha vira um redirecionamento para o app."""
    flow_token, invite_token = read_google_flow_cookie(request)
    if provider is None:
        result = google_uc.GoogleReturn(GoogleOutcome.FAILED)
    else:
        result = await google_uc.finish_google_login(
            db,
            clock,
            provider,
            flow_token=flow_token,
            state=state,
            code=code,
            error=error,
            ttl=timedelta(days=settings.session_ttl_days),
        )
    path = redirect_path(result.outcome, invite_token=invite_token, return_to=result.return_to)
    response = RedirectResponse(path, status.HTTP_303_SEE_OTHER)
    if result.session is not None:
        set_session_cookie(response, settings, result.session)
    if result.flow_token is not None:
        set_google_flow_cookie(response, settings, result.flow_token, invite_token, IDENTITY_TTL)
    elif not result.keep_flow:
        delete_google_flow_cookie(response, settings)
    return response


@router.get(
    "/google/pending",
    responses={
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse, "description": "No confirmed identity"}
    },
)
async def google_pending(request: Request, db: DbSession, clock: ClockDep) -> GooglePendingResponse:
    flow_token, _ = read_google_flow_cookie(request)
    pending = await google_uc.get_pending(db, clock, flow_token)
    return GooglePendingResponse(step=pending.step, email=pending.email)


@router.post(
    "/google/link",
    status_code=status.HTTP_204_NO_CONTENT,
    # O mesmo contador do login: aqui também se adivinha senha.
    dependencies=[Depends(login_rate_limit)],
    responses={
        status.HTTP_401_UNAUTHORIZED: {"description": "Invalid password"},
        status.HTTP_403_FORBIDDEN: {"model": ErrorResponse, "description": "Account suspended"},
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse, "description": "No confirmed identity"},
        status.HTTP_429_TOO_MANY_REQUESTS: {"description": "Too many login attempts"},
    },
)
async def link_google(
    body: GoogleLinkRequest,
    request: Request,
    response: Response,
    db: DbSession,
    hasher: HasherDep,
    clock: ClockDep,
    settings: SettingsDep,
) -> None:
    flow_token, _ = read_google_flow_cookie(request)
    try:
        session = await google_uc.link_google(
            db,
            hasher,
            clock,
            flow_token=flow_token,
            password=body.password,
            ttl=timedelta(days=settings.session_ttl_days),
        )
    except InvalidCredentials:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid password") from None
    set_session_cookie(response, settings, session)
    delete_google_flow_cookie(response, settings)


@router.post(
    "/google/signup",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(signup_rate_limit)],
    responses={
        status.HTTP_404_NOT_FOUND: {
            "model": ErrorResponse,
            "description": "Invalid invite or no confirmed identity",
        },
        status.HTTP_409_CONFLICT: {
            "model": ErrorResponse,
            "description": "Email already has an account",
        },
        status.HTTP_429_TOO_MANY_REQUESTS: {"description": "Too many attempts"},
    },
)
async def signup_google(
    body: GoogleSignupRequest,
    request: Request,
    response: Response,
    db: DbSession,
    clock: ClockDep,
    settings: SettingsDep,
) -> None:
    flow_token, _ = read_google_flow_cookie(request)
    session = await google_uc.signup_with_google(
        db,
        clock,
        flow_token=flow_token,
        language=body.language,
        level=body.cefr_level,
        time_zone=body.time_zone,
        ttl=timedelta(days=settings.session_ttl_days),
    )
    set_session_cookie(response, settings, session)
    delete_google_flow_cookie(response, settings)
