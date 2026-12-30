"""Regras do convite: situação e validação (RF-001, RN-001 a RN-004)."""

from datetime import datetime, timedelta
from enum import StrEnum

DEFAULT_DAYS = 7
DEFAULT_ACCOUNTS = 1
NOTE_MAX = 200
# Tetos técnicos: datas além do ano 9999 e a coluna `INTEGER`.
DAYS_MAX = 36_500
ACCOUNTS_MAX = 2_147_483_647


class InvalidInviteInput(ValueError):
    pass


class InviteStatus(StrEnum):
    VALID = "valid"
    CANCELLED = "cancelled"
    EXHAUSTED = "exhausted"
    EXPIRED = "expired"


def invite_status(
    *,
    cancelled_at: datetime | None,
    used_accounts: int,
    max_accounts: int,
    expires_at: datetime,
    now: datetime,
) -> InviteStatus:
    if cancelled_at is not None:
        return InviteStatus.CANCELLED
    if used_accounts >= max_accounts:
        return InviteStatus.EXHAUSTED
    if expires_at <= now:
        return InviteStatus.EXPIRED
    return InviteStatus.VALID


def invite_expires_at(now: datetime, days: int) -> datetime:
    if not 1 <= days <= DAYS_MAX:
        raise InvalidInviteInput(f"O prazo vai de 1 a {DAYS_MAX} dias")
    return now + timedelta(days=days)


def check_max_accounts(accounts: int) -> int:
    if not 1 <= accounts <= ACCOUNTS_MAX:
        raise InvalidInviteInput(f"A quantidade de contas vai de 1 a {ACCOUNTS_MAX}")
    return accounts


def normalize_note(note: str | None) -> str | None:
    note = (note or "").strip()
    if len(note) > NOTE_MAX:
        raise InvalidInviteInput(f"A anotação tem no máximo {NOTE_MAX} caracteres")
    return note or None
