"""Entrar, ligar e cadastrar com o Google (RF-019 a RF-021, §5.4 e §6.6 do blueprint)."""

import secrets
import uuid
from dataclasses import dataclass, field
from datetime import timedelta

import structlog
from sqlalchemy import delete, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import GoogleFlow, User
from app.application.accounts.errors import InviteInvalid
from app.application.accounts.invites import check_invite, is_invite_valid
from app.application.accounts.signup import GoogleCredential, create_account
from app.application.auth.dto import LoginResult
from app.application.auth.errors import GoogleFlowExpired
from app.application.auth.login import check_account_password
from app.application.auth.open_session import open_session
from app.domain.auth import hash_token
from app.domain.enrichment import CefrLevel
from app.domain.google_login import (
    FLOW_TTL,
    IDENTITY_TTL,
    ExistingAccount,
    GoogleOutcome,
    PendingStep,
    code_challenge,
    decide,
    safe_return_to,
)
from app.domain.languages import Language
from app.ports.clock import Clock
from app.ports.identity import GoogleIdentity, GoogleIdentityProvider, IdentityError
from app.ports.password_hasher import PasswordHasher

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class StartedFlow:
    # Só existe aqui e no cookie: o banco guarda o hash.
    token: str = field(repr=False)
    authorization_url: str = field(repr=False)


@dataclass(frozen=True)
class GoogleReturn:
    outcome: GoogleOutcome
    session: LoginResult | None = None
    return_to: str | None = None
    # Token novo, com a identidade confirmada (LINK e SIGNUP).
    flow_token: str | None = field(default=None, repr=False)
    # O fluxo do cookie não é o deste retorno e pode estar em curso em outra aba.
    keep_flow: bool = False


@dataclass(frozen=True)
class PendingIdentity:
    step: PendingStep
    email: str = field(repr=False)


@dataclass(frozen=True)
class _ConfirmedFlow:
    id: uuid.UUID
    sub: str = field(repr=False)
    email: str = field(repr=False)
    invite_id: uuid.UUID | None


async def start_google_login(
    db: AsyncSession,
    clock: Clock,
    provider: GoogleIdentityProvider,
    *,
    invite_token: str | None,
    return_to: str | None,
) -> StartedFlow:
    invite_id = None if invite_token is None else await check_invite(db, clock, invite_token)
    now = clock.now()
    await db.execute(delete(GoogleFlow).where(GoogleFlow.expires_at <= now))
    token, state, nonce = (secrets.token_urlsafe(32) for _ in range(3))
    verifier = secrets.token_urlsafe(64)
    db.add(
        GoogleFlow(
            token_hash=hash_token(token),
            state=state,
            nonce=nonce,
            code_verifier=verifier,
            invite_id=invite_id,
            return_to=safe_return_to(return_to),
            created_at=now,
            expires_at=now + FLOW_TTL,
        )
    )
    await db.commit()
    return StartedFlow(
        token=token,
        authorization_url=provider.authorization_url(state, nonce, code_challenge(verifier)),
    )


async def finish_google_login(
    db: AsyncSession,
    clock: Clock,
    provider: GoogleIdentityProvider,
    *,
    flow_token: str | None,
    state: str | None,
    code: str | None,
    error: str | None,
    ttl: timedelta,
) -> GoogleReturn:
    """Trata o retorno do Google. Nada do que ele manda vai para o log, só o motivo da falha."""
    flow = None
    if flow_token:
        flow = await db.scalar(
            select(GoogleFlow).where(GoogleFlow.token_hash == hash_token(flow_token))
        )
    if flow is None:
        # Pode ser a repetição de um retorno cujo cookie acabou de ser trocado.
        return _failed("flow_not_found", keep_flow=True)
    if flow.expires_at <= clock.now():
        return await _discard(db, flow.id, "flow_expired")
    if (
        flow.state is None
        or state is None
        or not secrets.compare_digest(flow.state.encode(), state.encode())
    ):
        return _failed("wrong_state", keep_flow=True)

    # Com commit antes da troca: de dois retornos iguais e simultâneos, só um passa.
    consumed = await db.scalar(
        update(GoogleFlow)
        .where(GoogleFlow.id == flow.id, GoogleFlow.state.is_not(None))
        .values(state=None)
        .returning(GoogleFlow.id)
        .execution_options(synchronize_session=False)
    )
    await db.commit()
    if consumed is None:
        return _failed("wrong_state", keep_flow=True)
    if error is not None or not code:
        return await _discard(
            db, flow.id, "cancelled" if error == "access_denied" else "provider_refused"
        )
    try:
        identity = await provider.exchange(code, flow.code_verifier, flow.nonce)
    except IdentityError as exc:
        return await _discard(db, flow.id, exc.code)
    return await _resolve(db, clock, flow, identity, ttl)


async def _resolve(
    db: AsyncSession,
    clock: Clock,
    flow: GoogleFlow,
    identity: GoogleIdentity,
    ttl: timedelta,
) -> GoogleReturn:
    users = list(
        await db.scalars(
            select(User).where(or_(User.google_sub == identity.sub, User.email == identity.email))
        )
    )
    # O identificador vem primeiro: o e-mail do Google pode ter mudado (RN-022).
    linked = next((user for user in users if user.google_sub == identity.sub), None)
    same_email = next((user for user in users if user.email == identity.email), None)
    invite_valid = (
        None if flow.invite_id is None else await is_invite_valid(db, clock, flow.invite_id)
    )
    outcome = decide(
        linked=_existing(linked), same_email=_existing(same_email), invite_valid=invite_valid
    )
    if outcome is GoogleOutcome.FAILED:
        # FAILED só sai de `decide` quando a conta do e-mail já tem outro Google.
        if same_email is not None:
            logger.warning("google_identity_conflict", user_id=str(same_email.id))
        return await _discard(db, flow.id, "linked_to_another_google")
    if outcome in (GoogleOutcome.LINK, GoogleOutcome.SIGNUP):
        token = await _confirm(db, clock, flow.id, identity)
        if token is None:
            return _failed("flow_expired")
        return GoogleReturn(outcome, flow_token=token)

    session = None
    if outcome is GoogleOutcome.LOGGED_IN and linked is not None:
        session = open_session(db, clock.now(), linked.id, ttl)
    await _delete_flow(db, flow.id)
    await db.commit()
    return GoogleReturn(outcome, session=session, return_to=flow.return_to)


def _existing(user: User | None) -> ExistingAccount | None:
    if user is None:
        return None
    return ExistingAccount(
        suspended=user.suspended_at is not None, has_google=user.google_sub is not None
    )


async def _confirm(
    db: AsyncSession, clock: Clock, flow_id: uuid.UUID, identity: GoogleIdentity
) -> str | None:
    """Guarda a identidade sob um token novo; None se o fluxo venceu e foi apagado na espera."""
    token = secrets.token_urlsafe(32)
    confirmed = await db.scalar(
        update(GoogleFlow)
        .where(GoogleFlow.id == flow_id)
        .values(
            token_hash=hash_token(token),
            google_sub=identity.sub,
            email=identity.email,
            expires_at=clock.now() + IDENTITY_TTL,
        )
        .returning(GoogleFlow.id)
        .execution_options(synchronize_session=False)
    )
    await db.commit()
    return None if confirmed is None else token


async def get_pending(db: AsyncSession, clock: Clock, flow_token: str | None) -> PendingIdentity:
    flow = await _confirmed_flow(db, clock, flow_token)
    account = (
        await db.execute(select(User.id, User.google_sub).where(User.email == flow.email))
    ).one_or_none()
    if account is not None:
        if account.google_sub is not None:
            raise GoogleFlowExpired
        return PendingIdentity(PendingStep.LINK, flow.email)
    if flow.invite_id is None:
        raise GoogleFlowExpired
    return PendingIdentity(PendingStep.SIGNUP, flow.email)


async def link_google(
    db: AsyncSession,
    hasher: PasswordHasher,
    clock: Clock,
    *,
    flow_token: str | None,
    password: str,
    ttl: timedelta,
) -> LoginResult:
    """Liga o Google à conta do mesmo e-mail, só com a senha dela (RN-023)."""
    # As travas põem em fila duas ligações simultâneas e uma suspensão em curso.
    flow = await _confirmed_flow(db, clock, flow_token, for_update=True)
    user = await db.scalar(
        select(User)
        .where(User.email == flow.email, User.google_sub.is_(None))
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if user is None:
        raise GoogleFlowExpired
    check_account_password(hasher, user, password)
    user.google_sub = flow.sub
    session = open_session(db, clock.now(), user.id, ttl)
    try:
        await _delete_flow(db, flow.id)
        await db.commit()
    except IntegrityError:
        # A identidade foi ligada a outra conta depois do retorno do Google.
        await db.rollback()
        raise GoogleFlowExpired from None
    logger.info("google_linked", user_id=str(user.id))
    return session


async def signup_with_google(
    db: AsyncSession,
    clock: Clock,
    *,
    flow_token: str | None,
    language: Language,
    level: CefrLevel,
    time_zone: str | None,
    ttl: timedelta,
) -> LoginResult:
    flow = await _confirmed_flow(db, clock, flow_token)
    if flow.invite_id is None:
        raise InviteInvalid
    return await create_account(
        db,
        clock,
        invite=flow.invite_id,
        credential=GoogleCredential(sub=flow.sub, flow_id=flow.id),
        email=flow.email,
        language=language,
        level=level,
        time_zone=time_zone,
        ttl=ttl,
    )


async def _confirmed_flow(
    db: AsyncSession, clock: Clock, flow_token: str | None, *, for_update: bool = False
) -> _ConfirmedFlow:
    if not flow_token:
        raise GoogleFlowExpired
    query = select(
        GoogleFlow.id, GoogleFlow.google_sub, GoogleFlow.email, GoogleFlow.invite_id
    ).where(GoogleFlow.token_hash == hash_token(flow_token), GoogleFlow.expires_at > clock.now())
    row = (await db.execute(query.with_for_update() if for_update else query)).one_or_none()
    if row is None or row.google_sub is None or row.email is None:
        raise GoogleFlowExpired
    return _ConfirmedFlow(row.id, row.google_sub, row.email, row.invite_id)


async def _delete_flow(db: AsyncSession, flow_id: uuid.UUID) -> None:
    await db.execute(
        delete(GoogleFlow)
        .where(GoogleFlow.id == flow_id)
        .execution_options(synchronize_session=False)
    )


async def _discard(db: AsyncSession, flow_id: uuid.UUID, reason: str) -> GoogleReturn:
    await _delete_flow(db, flow_id)
    await db.commit()
    return _failed(reason)


def _failed(reason: str, *, keep_flow: bool = False) -> GoogleReturn:
    logger.warning("google_login_failed", reason=reason)
    return GoogleReturn(GoogleOutcome.FAILED, keep_flow=keep_flow)
