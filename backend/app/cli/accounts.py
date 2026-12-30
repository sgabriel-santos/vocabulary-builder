"""Comandos de contas, limites e convites (RF-001, RF-008, RF-010 a RF-012)."""

import argparse
import asyncio
import sys
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.clock import SystemClock
from app.adapters.db.engine import build_engine, build_sessionmaker
from app.application.accounts.errors import AccountNotFound, InvalidCostLimit, InviteNotFound
from app.application.accounts.invites import (
    InviteRow,
    cancel_invite,
    create_invite,
    list_invites,
)
from app.application.accounts.limits import set_account_limit, set_global_limit
from app.application.accounts.overview import AccountsOverview, accounts_overview
from app.application.accounts.suspend import reactivate_account, suspend_account
from app.core.config import Settings
from app.domain.auth import normalize_email
from app.domain.enrichment import BUSINESS_TZ
from app.domain.invites import (
    DEFAULT_ACCOUNTS,
    DEFAULT_DAYS,
    InvalidInviteInput,
    InviteStatus,
)
from app.ports.clock import Clock

COMMANDS = (
    "list-accounts",
    "set-account-limit",
    "set-global-limit",
    "suspend-account",
    "reactivate-account",
    "create-invite",
    "list-invites",
    "cancel-invite",
)

_INVITE_STATUS = {
    InviteStatus.VALID: "válido",
    InviteStatus.CANCELLED: "cancelado",
    InviteStatus.EXHAUSTED: "esgotado",
    InviteStatus.EXPIRED: "vencido",
}


def add_account_commands(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    sub.add_parser("list-accounts", help="lista as contas, os limites e os gastos")
    account = sub.add_parser("set-account-limit", help="define o limite diário de uma conta")
    account.add_argument("email")
    account.add_argument("usd", help="US$ por dia; 0 pausa a IA da conta")
    total = sub.add_parser("set-global-limit", help="define o limite mensal de todas as contas")
    total.add_argument("usd", help="US$ por mês; 0 pausa a IA de todos")
    sub.add_parser("suspend-account", help="suspende uma conta").add_argument("email")
    sub.add_parser("reactivate-account", help="reativa uma conta").add_argument("email")
    invite = sub.add_parser("create-invite", help="cria um convite e mostra o link, só desta vez")
    invite.add_argument("--days", type=int, default=DEFAULT_DAYS, help="prazo do link, em dias")
    invite.add_argument(
        "--accounts", type=int, default=DEFAULT_ACCOUNTS, help="contas que o link pode criar"
    )
    invite.add_argument("--note", help='anotação para você (ex.: "Ana, inglês")')
    sub.add_parser("list-invites", help="lista os convites e as contas criadas com eles")
    sub.add_parser("cancel-invite", help="cancela um convite").add_argument("id")


def _format_table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> list[str]:
    widths = [max(len(line[i]) for line in (header, *rows)) for i in range(len(header))]
    return [
        "  ".join(cell.ljust(width) for cell, width in zip(line, widths, strict=True)).rstrip()
        for line in (header, *rows)
    ]


def _format_datetime(moment: datetime) -> str:
    return f"{moment.astimezone(BUSINESS_TZ):%d/%m/%Y %H:%M}"


def _format_invites(invites: list[InviteRow]) -> str:
    if not invites:
        return "Nenhum convite."
    rows = [
        (
            str(row.id),
            row.note or "-",
            _format_datetime(row.expires_at),
            _INVITE_STATUS[row.status],
            f"{row.used_accounts} de {row.max_accounts}",
            ", ".join(row.emails) or "-",
        )
        for row in invites
    ]
    return "\n".join(_format_table(("Id", "Anotação", "Prazo", "Situação", "Usos", "Contas"), rows))


def _format_overview(overview: AccountsOverview) -> str:
    header = ("E-mail", "Situação", "Limite/dia", "Hoje", "Mês", "Convite")
    rows = [
        (
            row.email,
            "suspensa" if row.suspended else "ativa",
            f"{row.daily_limit:.2f}",
            f"{row.spent_today:.4f}",
            f"{row.spent_month:.4f}",
            row.invite or "-",
        )
        for row in overview.accounts
    ]
    lines = _format_table(header, rows)
    lines.append(
        f"Total do mês: US$ {overview.month_spent:.4f} de US$ {overview.month_limit:.2f} (global)"
    )
    return "\n".join(lines)


async def run_account_command(
    db: AsyncSession, clock: Clock, args: argparse.Namespace, *, public_base_url: str
) -> int:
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
            case "create-invite":
                invite = await create_invite(
                    db, clock, days=args.days, accounts=args.accounts, note=args.note
                )
                print(f"Convite: {invite.id}")
                print(f"Prazo: {_format_datetime(invite.expires_at)}")
                print(f"Link (só aparece desta vez): {public_base_url}/invite/{invite.token}")
            case "list-invites":
                print(_format_invites(await list_invites(db, clock.now())))
            case "cancel-invite":
                previous = await cancel_invite(db, clock, args.id)
                state = (
                    "cancelado"
                    if previous is InviteStatus.VALID
                    else f"já estava {_INVITE_STATUS[previous]}"
                )
                print(f"Convite {args.id}: {state}")
    except AccountNotFound:
        print(f"Conta não encontrada: {args.email}", file=sys.stderr)
        return 1
    except InviteNotFound:
        print(f"Convite não encontrado: {args.id}", file=sys.stderr)
        return 1
    except (InvalidCostLimit, InvalidInviteInput) as exc:
        print(f"Valor inválido: {exc}", file=sys.stderr)
        return 1
    return 0


async def _run(settings: Settings, args: argparse.Namespace) -> int:
    engine = build_engine(settings)
    try:
        async with build_sessionmaker(engine)() as db:
            return await run_account_command(
                db, SystemClock(), args, public_base_url=settings.public_base_url
            )
    finally:
        await engine.dispose()


def cmd_account(settings: Settings, args: argparse.Namespace) -> int:
    return asyncio.run(_run(settings, args))
