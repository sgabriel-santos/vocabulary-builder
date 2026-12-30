"""Convites: criar, listar, cancelar e conferir (RF-001, RN-001 a RN-004)."""

import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Invite, User
from app.application.accounts.errors import InviteInvalid, InviteNotFound
from app.domain.auth import hash_token
from app.domain.invites import (
    DEFAULT_ACCOUNTS,
    DEFAULT_DAYS,
    InviteStatus,
    check_max_accounts,
    invite_expires_at,
    invite_status,
    normalize_note,
)
from app.ports.clock import Clock


@dataclass(frozen=True)
class CreatedInvite:
    id: uuid.UUID
    expires_at: datetime
    # Só existe aqui: o banco guarda o hash.
    token: str


@dataclass(frozen=True)
class InviteRow:
    id: uuid.UUID
    note: str | None
    expires_at: datetime
    status: InviteStatus
    used_accounts: int
    max_accounts: int
    emails: list[str]


def _status(invite: Invite, now: datetime) -> InviteStatus:
    return invite_status(
        cancelled_at=invite.cancelled_at,
        used_accounts=invite.used_accounts,
        max_accounts=invite.max_accounts,
        expires_at=invite.expires_at,
        now=now,
    )


async def create_invite(
    db: AsyncSession,
    clock: Clock,
    *,
    days: int = DEFAULT_DAYS,
    accounts: int = DEFAULT_ACCOUNTS,
    note: str | None = None,
) -> CreatedInvite:
    now = clock.now()
    token = secrets.token_urlsafe(32)
    invite = Invite(
        token_hash=hash_token(token),
        note=normalize_note(note),
        max_accounts=check_max_accounts(accounts),
        expires_at=invite_expires_at(now, days),
        created_at=now,
    )
    db.add(invite)
    await db.commit()
    return CreatedInvite(id=invite.id, expires_at=invite.expires_at, token=token)


async def list_invites(db: AsyncSession, now: datetime) -> list[InviteRow]:
    emails: dict[uuid.UUID, list[str]] = {}
    accounts = await db.execute(
        select(Invite.id, User.email).join(User, User.invite_id == Invite.id).order_by(User.email)
    )
    for invite_id, email in accounts:
        emails.setdefault(invite_id, []).append(email)
    invites = await db.scalars(select(Invite).order_by(Invite.created_at, Invite.id))
    return [
        InviteRow(
            id=invite.id,
            note=invite.note,
            expires_at=invite.expires_at,
            status=_status(invite, now),
            used_accounts=invite.used_accounts,
            max_accounts=invite.max_accounts,
            emails=emails.get(invite.id, []),
        )
        for invite in invites
    ]


async def cancel_invite(db: AsyncSession, clock: Clock, invite_id: str) -> InviteStatus:
    """Devolve a situação anterior; só um convite válido muda."""
    try:
        key = uuid.UUID(invite_id)
    except ValueError:
        raise InviteNotFound(invite_id) from None
    # A trava espera um cadastro em curso com o mesmo convite.
    invite = await db.scalar(select(Invite).where(Invite.id == key).with_for_update())
    if invite is None:
        raise InviteNotFound(invite_id)
    now = clock.now()
    previous = _status(invite, now)
    if previous is InviteStatus.VALID:
        invite.cancelled_at = now
    await db.commit()
    return previous


async def check_invite(db: AsyncSession, clock: Clock, token: str) -> uuid.UUID:
    """Só lê: abrir o link não gasta o convite (RN-002)."""
    invite = await db.scalar(select(Invite).where(Invite.token_hash == hash_token(token)))
    if invite is None or _status(invite, clock.now()) is not InviteStatus.VALID:
        raise InviteInvalid
    return invite.id


async def is_invite_valid(db: AsyncSession, clock: Clock, invite_id: uuid.UUID) -> bool:
    invite = await db.scalar(
        select(Invite).where(Invite.id == invite_id).execution_options(populate_existing=True)
    )
    return invite is not None and _status(invite, clock.now()) is InviteStatus.VALID
