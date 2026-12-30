"""Cadastro com convite (RF-003, RN-001, RN-002, RN-005)."""

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta

import structlog
from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import GoogleFlow, Invite, User, UserSettings
from app.application.accounts.errors import EmailTaken, InviteInvalid
from app.application.accounts.invites import check_invite
from app.application.auth.dto import LoginResult
from app.application.auth.open_session import open_session
from app.application.languages.profile import start_first_language
from app.domain.auth import check_password, hash_token, parse_email
from app.domain.enrichment import DEFAULT_DAILY_COST_LIMIT, CefrLevel
from app.domain.languages import Language
from app.domain.time_zones import is_known_time_zone
from app.ports.clock import Clock
from app.ports.password_hasher import PasswordHasher

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class PasswordCredential:
    password_hash: str = field(repr=False)


@dataclass(frozen=True)
class GoogleCredential:
    sub: str = field(repr=False)
    # Fluxo que confirmou a identidade; apagado junto com a criação da conta.
    flow_id: uuid.UUID


type Credential = PasswordCredential | GoogleCredential


async def check_signup_email(
    db: AsyncSession, clock: Clock, *, invite_token: str, email: str
) -> None:
    """Passo 1 do cadastro. Só lê: não reserva o e-mail nem gasta o convite."""
    await check_invite(db, clock, invite_token)
    email = parse_email(email)
    if await db.scalar(select(User.id).where(User.email == email)) is not None:
        raise EmailTaken


async def signup_with_password(
    db: AsyncSession,
    hasher: PasswordHasher,
    clock: Clock,
    *,
    invite_token: str,
    email: str,
    password: str,
    language: Language,
    level: CefrLevel,
    time_zone: str | None,
    ttl: timedelta,
) -> LoginResult:
    # Antes do hash, que é caro: sem convite válido, a rota pública não o calcula.
    await check_signup_email(db, clock, invite_token=invite_token, email=email)
    check_password(password)
    await db.commit()  # encerra a leitura: nenhuma transação aberta durante o hash
    credential = PasswordCredential(hasher.hash(password))
    return await create_account(
        db,
        clock,
        invite=invite_token,
        credential=credential,
        email=email,
        language=language,
        level=level,
        time_zone=time_zone,
        ttl=ttl,
    )


async def create_account(
    db: AsyncSession,
    clock: Clock,
    *,
    invite: str | uuid.UUID,
    credential: Credential,
    email: str,
    language: Language,
    level: CefrLevel,
    time_zone: str | None,
    ttl: timedelta,
) -> LoginResult:
    """Gasta um uso do convite (token ou id), cria a conta e abre a sessão, tudo ou nada."""
    email = parse_email(email)
    now = clock.now()
    # A trava da linha põe em fila os cadastros com o mesmo convite; cada um reavalia o filtro.
    invite_id = await db.scalar(
        update(Invite)
        .where(
            Invite.id == invite
            if isinstance(invite, uuid.UUID)
            else Invite.token_hash == hash_token(invite),
            Invite.cancelled_at.is_(None),
            Invite.expires_at > now,
            Invite.used_accounts < Invite.max_accounts,
        )
        .values(used_accounts=Invite.used_accounts + 1)
        .returning(Invite.id)
        .execution_options(synchronize_session=False)
    )
    if invite_id is None:
        await db.rollback()
        raise InviteInvalid

    user_id = await insert_account(
        db,
        now,
        credential=credential,
        email=email,
        language=language,
        level=level,
        time_zone=time_zone,
        invite_id=invite_id,
    )
    if user_id is None:
        await db.rollback()  # devolve o uso do convite
        raise EmailTaken
    session = open_session(db, now, user_id, ttl)
    if isinstance(credential, GoogleCredential):
        await db.execute(delete(GoogleFlow).where(GoogleFlow.id == credential.flow_id))
    await db.commit()
    logger.info(
        "account_created",
        user_id=str(user_id),
        method="google" if isinstance(credential, GoogleCredential) else "password",
        invite_id=str(invite_id),
    )
    return session


async def insert_account(
    db: AsyncSession,
    now: datetime,
    *,
    credential: Credential,
    email: str,
    language: Language,
    level: CefrLevel,
    time_zone: str | None = None,
    invite_id: uuid.UUID | None = None,
) -> uuid.UUID | None:
    """Conta, idioma ativo e limites padrão; None se ela já existe. Não faz commit."""
    known_zone = time_zone is not None and is_known_time_zone(time_zone)
    user_id: uuid.UUID | None = await db.scalar(
        insert(User)
        .values(
            email=email,
            password_hash=(
                credential.password_hash if isinstance(credential, PasswordCredential) else None
            ),
            google_sub=credential.sub if isinstance(credential, GoogleCredential) else None,
            # Sem fuso válido, o aparelho o informa ao abrir o app (F-26).
            time_zone=time_zone if known_zone else None,
            invite_id=invite_id,
        )
        .on_conflict_do_nothing()
        .returning(User.id)
    )
    if user_id is None:
        return None
    start_first_language(db, now, user_id, language, level)
    db.add(UserSettings(user_id=user_id, daily_cost_limit_usd=DEFAULT_DAILY_COST_LIMIT))
    return user_id
