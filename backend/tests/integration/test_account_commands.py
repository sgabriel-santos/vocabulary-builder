"""Comandos de contas e limites da CLI (RF-008, RF-010, RF-011, RF-012)."""

import argparse
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import ServiceLimits, User, UserSettings
from app.application.accounts.errors import AccountNotFound, InvalidCostLimit
from app.application.accounts.limits import set_account_limit, set_global_limit
from app.application.accounts.overview import AccountRow, accounts_overview
from app.cli import __main__ as cli
from app.cli.accounts import COMMANDS, add_account_commands, run_account_command
from tests.factories import make_call_log, make_invite, set_daily_limit
from tests.fakes.clock import FakeClock

# 12:00 em Brasília.
NOW = datetime(2026, 12, 15, 15, tzinfo=UTC)

BASE_URL = "https://app.example.com"


async def _user(db: AsyncSession, email: str = "cli@example.com") -> User:
    user = User(email=email, password_hash="x")
    db.add(user)
    await db.flush()
    return user


async def _daily_limit(db: AsyncSession, user: User) -> Decimal | None:
    return await db.scalar(
        select(UserSettings.daily_cost_limit_usd).where(UserSettings.user_id == user.id)
    )


async def _global_limit(db: AsyncSession) -> Decimal | None:
    return await db.scalar(select(ServiceLimits.monthly_cost_limit_usd))


async def _run(db: AsyncSession, *argv: str) -> int:
    parser = argparse.ArgumentParser()
    add_account_commands(parser.add_subparsers(dest="command"))
    return await run_account_command(
        db, FakeClock(NOW), parser.parse_args(argv), public_base_url=BASE_URL
    )


@pytest.mark.parametrize("value", ["-0.01", "10.01", "0.205", "abc", "", "0,20", "NaN", "Infinity"])
async def test_account_limit_refuses_invalid_values(db_session: AsyncSession, value: str) -> None:
    user = await _user(db_session)

    with pytest.raises(InvalidCostLimit):
        await set_account_limit(db_session, FakeClock(NOW), user.email, value)

    assert await _daily_limit(db_session, user) is None


@pytest.mark.parametrize("value", ["-1", "1000000", "20.001", "1e999999999", "vinte"])
async def test_global_limit_refuses_invalid_values(db_session: AsyncSession, value: str) -> None:
    with pytest.raises(InvalidCostLimit):
        await set_global_limit(db_session, FakeClock(NOW), value)

    assert await _global_limit(db_session) == Decimal("20.00")


async def test_account_limit_creates_and_then_updates_the_settings_row(
    db_session: AsyncSession,
) -> None:
    user = await _user(db_session)
    clock = FakeClock(NOW)

    assert await set_account_limit(db_session, clock, " CLI@Example.com ", "0") == 0
    assert await _daily_limit(db_session, user) == 0

    await set_account_limit(db_session, clock, user.email, "10")
    assert await _daily_limit(db_session, user) == Decimal("10.00")


async def test_limit_of_unknown_account(db_session: AsyncSession) -> None:
    with pytest.raises(AccountNotFound):
        await set_account_limit(db_session, FakeClock(NOW), "nobody@example.com", "0.20")


async def test_overview_matches_the_call_logs(db_session: AsyncSession) -> None:
    ana = await _user(db_session, "ana@example.com")
    bia = await _user(db_session, "bia@example.com")
    bia.suspended_at = NOW
    bia.invite_id = (await make_invite(db_session, note="Bia, coreano")).id
    await set_daily_limit(db_session, ana, "0.50")
    await make_call_log(db_session, ana, "0.10", NOW)
    await make_call_log(db_session, ana, "0.20", NOW - timedelta(days=2))
    # Mês anterior em Brasília, embora já seja dezembro em UTC.
    await make_call_log(db_session, ana, "5", datetime(2026, 12, 1, 2, tzinfo=UTC))
    await make_call_log(db_session, bia, "0.03", NOW)

    overview = await accounts_overview(db_session, NOW)

    rows = {row.email: row for row in overview.accounts}
    assert rows[ana.email] == AccountRow(
        ana.email, False, Decimal("0.50"), Decimal("0.10"), Decimal("0.30"), None
    )
    assert rows[bia.email] == AccountRow(
        bia.email, True, Decimal("0.20"), Decimal("0.03"), Decimal("0.03"), "Bia, coreano"
    )
    assert (overview.month_spent, overview.month_limit) == (Decimal("0.33"), Decimal("20.00"))


async def test_commands_and_exit_codes(
    db_session: AsyncSession, capsys: pytest.CaptureFixture[str]
) -> None:
    user = await _user(db_session)

    assert await _run(db_session, "set-account-limit", "CLI@Example.com", "0.30") == 0
    assert await _run(db_session, "set-global-limit", "15") == 0
    assert await _run(db_session, "suspend-account", user.email) == 0
    assert await _run(db_session, "suspend-account", user.email) == 0
    assert await _run(db_session, "list-accounts") == 0
    assert await _run(db_session, "reactivate-account", user.email) == 0
    assert await _run(db_session, "reactivate-account", user.email) == 0
    out = capsys.readouterr().out
    for expected in (
        "Limite diário de cli@example.com: US$ 0.30",
        "Limite global mensal: US$ 15.00",
        "já estava suspensa",
        "suspensa  0.30",
        "de US$ 15.00 (global)",
        "já estava ativa",
    ):
        assert expected in out

    for argv in (
        ("set-account-limit", "nobody@example.com", "1"),
        ("suspend-account", "nobody@example.com"),
        ("reactivate-account", "nobody@example.com"),
        ("set-account-limit", user.email, "11"),
        ("set-global-limit", "-5"),
    ):
        assert await _run(db_session, *argv) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "Conta não encontrada: nobody@example.com" in captured.err
    assert "Valor inválido" in captured.err


def test_main_dispatches_the_account_commands(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[str] = []
    monkeypatch.setattr(cli, "get_settings", lambda: None)
    monkeypatch.setattr(cli, "cmd_account", lambda settings, args: seen.append(args.command) or 0)
    values = {
        "list-accounts": [],
        "set-account-limit": ["a@b.com", "1"],
        "set-global-limit": ["1"],
        "create-invite": [],
        "list-invites": [],
    }

    for command in COMMANDS:
        extra = values.get(command, ["a@b.com"])
        assert cli.main([command, *extra]) == 0

    assert seen == list(COMMANDS)
