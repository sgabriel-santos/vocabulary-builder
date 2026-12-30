"""Convites pela CLI e pelos casos de uso (RF-001, RN-001 a RN-004)."""

import argparse
import re
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Invite, User
from app.application.accounts.errors import InviteInvalid, InviteNotFound
from app.application.accounts.invites import (
    cancel_invite,
    check_invite,
    create_invite,
    list_invites,
)
from app.cli.accounts import add_account_commands, run_account_command
from app.domain.auth import hash_token
from app.domain.invites import InviteStatus
from tests.factories import make_invite
from tests.fakes.clock import FakeClock

# 23:30 do dia 14 em Brasília.
NOW = datetime(2026, 12, 15, 2, 30, tzinfo=UTC)
LATER = NOW + timedelta(days=1)


async def _run(db: AsyncSession, *argv: str) -> int:
    parser = argparse.ArgumentParser()
    add_account_commands(parser.add_subparsers(dest="command"))
    return await run_account_command(
        db, FakeClock(NOW), parser.parse_args(argv), public_base_url="https://app.example.com"
    )


async def test_printed_link_works_and_only_the_hash_is_stored(
    db_session: AsyncSession, capsys: pytest.CaptureFixture[str]
) -> None:
    assert await _run(db_session, "create-invite") == 0

    out = capsys.readouterr().out
    match = re.search(r"https://app\.example\.com/invite/(\S{43})\n", out)
    assert match is not None
    token = match.group(1)
    invite = (await db_session.scalars(select(Invite))).one()
    assert invite.token_hash == hash_token(token)
    assert (invite.max_accounts, invite.used_accounts, invite.note) == (1, 0, None)
    assert invite.expires_at == NOW + timedelta(days=7)
    assert str(invite.id) in out
    assert "Prazo: 21/12/2026 23:30" in out
    assert await check_invite(db_session, FakeClock(NOW), token) == invite.id

    # O link não volta a aparecer.
    assert await _run(db_session, "list-invites") == 0
    listed = capsys.readouterr().out
    assert str(invite.id) in listed
    assert token not in listed
    assert invite.token_hash not in listed


async def test_custom_values(db_session: AsyncSession) -> None:
    argv = ("create-invite", "--days", "30", "--accounts", "5", "--note", " Turma ")
    assert await _run(db_session, *argv) == 0

    invite = (await db_session.scalars(select(Invite))).one()
    assert (invite.max_accounts, invite.note) == (5, "Turma")
    assert invite.expires_at == NOW + timedelta(days=30)


@pytest.mark.parametrize(
    "argv", [("--days", "0"), ("--accounts", "0"), ("--days", "999999999"), ("--note", "a" * 201)]
)
async def test_invalid_values_create_nothing(
    db_session: AsyncSession, capsys: pytest.CaptureFixture[str], argv: tuple[str, str]
) -> None:
    assert await _run(db_session, "create-invite", *argv) == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert "Valor inválido" in captured.err
    assert await db_session.scalar(select(func.count()).select_from(Invite)) == 0


async def test_every_invalid_invite_gives_the_same_error(db_session: AsyncSession) -> None:
    await make_invite(db_session, token="expired", expires_at=NOW)
    await make_invite(db_session, token="exhausted", used_accounts=1, expires_at=LATER)
    await make_invite(db_session, token="cancelled", cancelled_at=NOW, expires_at=LATER)

    for token in ("expired", "exhausted", "cancelled", "unknown", ""):
        with pytest.raises(InviteInvalid):
            await check_invite(db_session, FakeClock(NOW), token)


async def test_checking_does_not_use_the_invite(db_session: AsyncSession) -> None:
    created = await create_invite(db_session, FakeClock(NOW))

    for _ in range(3):
        await check_invite(db_session, FakeClock(NOW), created.token)

    assert await db_session.scalar(select(Invite.used_accounts)) == 0


async def test_cancel_blocks_the_link_and_keeps_the_accounts(
    db_session: AsyncSession, capsys: pytest.CaptureFixture[str]
) -> None:
    invite = await make_invite(
        db_session, token="shared", note="Ana", max_accounts=5, used_accounts=2, expires_at=LATER
    )
    for name in ("bia", "ana"):
        db_session.add(User(email=f"{name}@example.com", password_hash="x", invite_id=invite.id))
    await db_session.flush()

    assert await _run(db_session, "cancel-invite", str(invite.id)) == 0
    assert await _run(db_session, "cancel-invite", str(invite.id)) == 0

    out = capsys.readouterr().out
    assert f"Convite {invite.id}: cancelado\n" in out
    assert "já estava cancelado" in out
    with pytest.raises(InviteInvalid):
        await check_invite(db_session, FakeClock(NOW), "shared")
    [row] = await list_invites(db_session, NOW)
    assert (row.status, row.used_accounts) == (InviteStatus.CANCELLED, 2)
    assert row.emails == ["ana@example.com", "bia@example.com"]
    accounts = await db_session.scalars(select(User).where(User.invite_id == invite.id))
    assert all(user.suspended_at is None for user in accounts)

    assert await _run(db_session, "list-invites") == 0
    listed = capsys.readouterr().out
    assert re.search(r"Ana +15/12/2026 23:30 +cancelado +2 de 5 +ana@example.com, bia@", listed)


async def test_cancel_reports_invites_that_were_already_over(db_session: AsyncSession) -> None:
    expired = await make_invite(db_session, token="expired", expires_at=NOW)
    exhausted = await make_invite(db_session, token="full", used_accounts=1, expires_at=LATER)
    clock = FakeClock(NOW)

    assert await cancel_invite(db_session, clock, str(expired.id)) is InviteStatus.EXPIRED
    assert await cancel_invite(db_session, clock, str(exhausted.id)) is InviteStatus.EXHAUSTED
    assert expired.cancelled_at is None
    assert exhausted.cancelled_at is None


@pytest.mark.parametrize("invite_id", [str(uuid.uuid7()), "abc"])
async def test_cancel_unknown_invite(
    db_session: AsyncSession, capsys: pytest.CaptureFixture[str], invite_id: str
) -> None:
    with pytest.raises(InviteNotFound):
        await cancel_invite(db_session, FakeClock(NOW), invite_id)

    assert await _run(db_session, "cancel-invite", invite_id) == 1
    assert f"Convite não encontrado: {invite_id}" in capsys.readouterr().err


async def test_list_without_invites(
    db_session: AsyncSession, capsys: pytest.CaptureFixture[str]
) -> None:
    assert await _run(db_session, "list-invites") == 0
    assert capsys.readouterr().out == "Nenhum convite.\n"
