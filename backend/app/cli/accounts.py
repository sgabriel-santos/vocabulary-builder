"""Comandos de contas e limites (RF-008, RF-010 a RF-012)."""

import argparse
import asyncio
import sys

from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.clock import SystemClock
from app.adapters.db.engine import build_engine, build_sessionmaker
from app.application.accounts.errors import AccountNotFound, InvalidCostLimit
from app.application.accounts.limits import set_account_limit, set_global_limit
from app.application.accounts.overview import AccountsOverview, accounts_overview
from app.application.accounts.suspend import reactivate_account, suspend_account
from app.core.config import Settings
from app.domain.auth import normalize_email
from app.ports.clock import Clock

COMMANDS = (
    "list-accounts",
    "set-account-limit",
    "set-global-limit",
    "suspend-account",
    "reactivate-account",
)


def add_account_commands(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    sub.add_parser("list-accounts", help="lista as contas, os limites e os gastos")
    account = sub.add_parser("set-account-limit", help="define o limite diário de uma conta")
    account.add_argument("email")
    account.add_argument("usd", help="US$ por dia; 0 pausa a IA da conta")
    total = sub.add_parser("set-global-limit", help="define o limite mensal de todas as contas")
    total.add_argument("usd", help="US$ por mês; 0 pausa a IA de todos")
    sub.add_parser("suspend-account", help="suspende uma conta").add_argument("email")
    sub.add_parser("reactivate-account", help="reativa uma conta").add_argument("email")


def _format_overview(overview: AccountsOverview) -> str:
    header = ("E-mail", "Situação", "Limite/dia", "Hoje", "Mês")
    rows = [
        (
            row.email,
            "suspensa" if row.suspended else "ativa",
            f"{row.daily_limit:.2f}",
            f"{row.spent_today:.4f}",
            f"{row.spent_month:.4f}",
        )
        for row in overview.accounts
    ]
    widths = [max(len(line[i]) for line in (header, *rows)) for i in range(len(header))]
    lines = [
        "  ".join(cell.ljust(width) for cell, width in zip(line, widths, strict=True)).rstrip()
        for line in (header, *rows)
    ]
    lines.append(
        f"Total do mês: US$ {overview.month_spent:.4f} de US$ {overview.month_limit:.2f} (global)"
    )
    return "\n".join(lines)


async def run_account_command(db: AsyncSession, clock: Clock, args: argparse.Namespace) -> int:
    try:
        match args.command:
            case "list-accounts":
                print(_format_overview(await accounts_overview(db, clock.now())))
            case "set-account-limit":
                amount = await set_account_limit(db, clock, args.email, args.usd)
                print(f"Limite diário de {normalize_email(args.email)}: US$ {amount}")
            case "set-global-limit":
                amount = await set_global_limit(db, clock, args.usd)
                print(f"Limite global mensal: US$ {amount}")
            case "suspend-account":
                changed = await suspend_account(db, clock, args.email)
                state = "suspensa" if changed else "já estava suspensa"
                print(f"Conta {normalize_email(args.email)}: {state}")
            case "reactivate-account":
                changed = await reactivate_account(db, clock, args.email)
                state = "reativada" if changed else "já estava ativa"
                print(f"Conta {normalize_email(args.email)}: {state}")
    except AccountNotFound:
        print(f"Conta não encontrada: {args.email}", file=sys.stderr)
        return 1
    except InvalidCostLimit as exc:
        print(f"Valor inválido: {exc}", file=sys.stderr)
        return 1
    return 0


async def _run(settings: Settings, args: argparse.Namespace) -> int:
    engine = build_engine(settings)
    try:
        async with build_sessionmaker(engine)() as db:
            return await run_account_command(db, SystemClock(), args)
    finally:
        await engine.dispose()


def cmd_account(settings: Settings, args: argparse.Namespace) -> int:
    return asyncio.run(_run(settings, args))
