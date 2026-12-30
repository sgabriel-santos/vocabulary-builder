"""CLI administrativa: `python -m app.cli <comando>`.

- create-user <email>: cria um usuário (senha via prompt, nunca por argumento).
- seed-dev: cria o usuário de desenvolvimento (idempotente; recusado em produção).
- reenrich-legacy [--language ko] [--dry-run]: enfileira os termos enriquecidos com um prompt
  antigo: sem idioma, os do prompt v1 (RF-019 da E3); com idioma, só os daquele idioma fora da
  versão atual do prompt (FRD da F-21, §12).
- generate-vapid-keys --out <arquivo>: grava a chave privada do Web Push e imprime a pública.
- send-test-push <email> [--delay 20]: mostra a situação dos lembretes da conta e envia um aviso
  de teste aos aparelhos dela. Precisa da chave privada: em produção, rodar no serviço `worker`.
- list-accounts: contas, situação, limite diário, gasto do dia e do mês, e o total do mês.
- set-account-limit <email> <usd> / set-global-limit <usd>: limites de gasto com IA; 0 pausa.
- suspend-account <email> / reactivate-account <email>: suspensão, sem apagar dados.
- create-invite [--days 7] [--accounts 1] [--note "..."]: cria um convite; o link só aparece aqui.
- list-invites / cancel-invite <id>: convites, com as contas criadas; cancelar não as afeta.
"""

import argparse
import asyncio
import getpass
import os
import sys
from pathlib import Path

from sqlalchemy import select

from app.adapters.clock import SystemClock
from app.adapters.db.engine import build_engine, build_sessionmaker
from app.adapters.db.models import User
from app.adapters.push.web_push import generate_vapid_keys, vapid_keys_match
from app.adapters.security.argon2_hasher import Argon2PasswordHasher
from app.application.auth.create_user import create_user
from app.application.auth.errors import UserAlreadyExists
from app.application.enrichment.reenrich_legacy import enqueue_legacy, estimate_legacy
from app.application.languages.profile import ensure_default_language
from app.application.reminders.diagnostics import (
    ReminderDiagnosis,
    diagnose_reminders,
    send_test_push,
)
from app.cli.accounts import COMMANDS as ACCOUNT_COMMANDS
from app.cli.accounts import add_account_commands, cmd_account
from app.core.config import Settings, get_settings
from app.core.container import get_push_sender
from app.domain.auth import InvalidUserInput, normalize_email
from app.domain.languages import LANGUAGES, Language
from app.domain.push import PushOutcome, service_host


async def _create_user(settings: Settings, email: str, password: str) -> None:
    engine = build_engine(settings)
    try:
        async with build_sessionmaker(engine)() as db:
            try:
                await create_user(
                    db, Argon2PasswordHasher(), SystemClock(), email=email, password=password
                )
            except UserAlreadyExists:
                # Usuário de antes dos idiomas: garante o perfil mínimo (RN-005).
                user_id = await db.scalar(
                    select(User.id).where(User.email == normalize_email(email))
                )
                if user_id is not None:
                    await ensure_default_language(db, SystemClock(), user_id)
                raise
    finally:
        await engine.dispose()


def cmd_create_user(settings: Settings, email: str) -> int:
    password = getpass.getpass("Senha: ")
    if getpass.getpass("Confirme a senha: ") != password:
        print("As senhas não conferem.", file=sys.stderr)
        return 1
    try:
        asyncio.run(_create_user(settings, email, password))
    except InvalidUserInput as exc:
        print(f"Dados inválidos: {exc}", file=sys.stderr)
        return 1
    except UserAlreadyExists:
        print(f"Já existe um usuário com o e-mail {email}.", file=sys.stderr)
        return 1
    print(f"Usuário criado: {email}")
    return 0


def cmd_seed_dev(settings: Settings) -> int:
    if settings.app_env == "production":
        print("seed-dev não pode rodar em produção.", file=sys.stderr)
        return 1
    email = settings.seed_user_email
    try:
        asyncio.run(_create_user(settings, email, settings.seed_user_password.get_secret_value()))
    except UserAlreadyExists:
        print(f"Usuário de desenvolvimento já existe: {email}")
        return 0
    except InvalidUserInput as exc:
        print(f"SEED_USER_* inválido: {exc}", file=sys.stderr)
        return 1
    print(f"Usuário de desenvolvimento criado: {email}")
    return 0


async def _reenrich_legacy(settings: Settings, *, dry_run: bool, language: Language | None) -> str:
    engine = build_engine(settings)
    clock = SystemClock()
    scope = f" ({LANGUAGES[language].name_pt.lower()})" if language else ""
    try:
        async with build_sessionmaker(engine)() as db:
            if not dry_run:
                return f"Termos enfileirados{scope}: {await enqueue_legacy(db, clock, language)}"
            estimate = await estimate_legacy(db, clock.now(), language)
    finally:
        await engine.dispose()
    cost = (
        f"custo estimado ~US$ {estimate.cost_usd:.4f}"
        if estimate.cost_usd is not None
        else "sem custo médio ainda"
    )
    return f"Termos a reprocessar{scope}: {estimate.count} ({cost})"


def cmd_reenrich_legacy(settings: Settings, *, dry_run: bool, language: Language | None) -> int:
    print(asyncio.run(_reenrich_legacy(settings, dry_run=dry_run, language=language)))
    return 0


def cmd_generate_vapid_keys(out: Path) -> int:
    private_key, public_key = generate_vapid_keys()
    try:
        # `O_EXCL`: trocar a chave invalida todos os aparelhos registrados.
        descriptor = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        print(f"O arquivo {out} já existe; nada foi gravado.", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Não foi possível gravar {out}: {exc}", file=sys.stderr)
        return 1
    with os.fdopen(descriptor, "w") as file:
        file.write(private_key)
    print(f"VAPID_PUBLIC_KEY={public_key}")
    return 0


async def _diagnose(settings: Settings, email: str) -> ReminderDiagnosis | None:
    engine = build_engine(settings)
    try:
        async with build_sessionmaker(engine)() as db:
            return await diagnose_reminders(db, email, SystemClock().now())
    finally:
        await engine.dispose()


def _print_diagnosis(diagnosis: ReminderDiagnosis) -> None:
    tz = diagnosis.time_zone
    now = SystemClock().now().astimezone(tz)
    print(f"Agora no fuso da conta ({tz.key}): {now:%H:%M}")
    print(f"Lembretes ligados: {'sim' if diagnosis.enabled else 'não'}")
    if diagnosis.reminder_time is not None:
        print(f"Horário: {diagnosis.reminder_time:%H:%M}")
    if diagnosis.schedule_updated_at is not None:
        updated = diagnosis.schedule_updated_at.astimezone(tz)
        print(f"Ligado ou alterado em: {updated:%d/%m %H:%M}")
    print(f"Estudou hoje: {'sim' if diagnosis.studied_today else 'não'}")
    slots = [f"{slot} ({kind or 'sem aviso'})" for slot, kind in diagnosis.slots_today]
    print(f"Avisos decididos hoje: {', '.join(slots) or 'nenhum'}")
    print(f"Aparelhos registrados: {len(diagnosis.targets)}", flush=True)


async def _send_test_push(settings: Settings, email: str, delay: int) -> int:
    diagnosis = await _diagnose(settings, email)
    if diagnosis is None:
        print("Conta não encontrada.", file=sys.stderr)
        return 1
    _print_diagnosis(diagnosis)
    if not diagnosis.targets:
        print("Nenhum aparelho para receber: ative os lembretes no celular.", file=sys.stderr)
        return 1
    sender = get_push_sender(settings)
    private_key, public_key = settings.vapid_private_key, settings.vapid_public_key
    if sender is None or private_key is None or public_key is None:
        print("Chaves VAPID ausentes: em produção, rode no serviço worker.", file=sys.stderr)
        return 1
    if not vapid_keys_match(private_key.get_secret_value(), public_key):
        print("As chaves VAPID são de pares diferentes.", file=sys.stderr)
        return 1
    print(f"Feche o app e bloqueie a tela: envio em {delay} segundos.", flush=True)
    await asyncio.sleep(delay)
    results = await send_test_push(sender, diagnosis.targets)
    for target, result in zip(diagnosis.targets, results, strict=True):
        status = result.status_code or "sem resposta"
        print(f"{service_host(target.endpoint)}: {result.outcome.value} ({status})")
    return 0 if all(r.outcome is PushOutcome.ACCEPTED for r in results) else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("create-user", help="cria um usuário (senha via prompt)")
    create.add_argument("email")
    sub.add_parser("seed-dev", help="cria o usuário de desenvolvimento")
    reenrich = sub.add_parser(
        "reenrich-legacy", help="enfileira os termos enriquecidos com um prompt antigo"
    )
    reenrich.add_argument(
        "--language",
        type=Language,
        choices=list(Language),
        help="só termos deste idioma fora da versão atual do prompt; sem ele, os do prompt v1",
    )
    reenrich.add_argument(
        "--dry-run", action="store_true", help="só mostra a quantidade e o custo estimado"
    )
    vapid = sub.add_parser("generate-vapid-keys", help="gera o par de chaves do Web Push")
    vapid.add_argument("--out", type=Path, required=True, help="arquivo da chave privada (novo)")
    test_push = sub.add_parser(
        "send-test-push", help="mostra a situação dos lembretes da conta e envia um aviso de teste"
    )
    test_push.add_argument("email")
    test_push.add_argument(
        "--delay", type=int, default=20, help="segundos até o envio, para fechar o app"
    )
    add_account_commands(sub)
    args = parser.parse_args(argv)

    if args.command == "generate-vapid-keys":
        return cmd_generate_vapid_keys(args.out)
    settings = get_settings()
    if args.command in ACCOUNT_COMMANDS:
        return cmd_account(settings, args)
    if args.command == "create-user":
        return cmd_create_user(settings, args.email)
    if args.command == "reenrich-legacy":
        return cmd_reenrich_legacy(settings, dry_run=args.dry_run, language=args.language)
    if args.command == "send-test-push":
        return asyncio.run(_send_test_push(settings, args.email, args.delay))
    return cmd_seed_dev(settings)


if __name__ == "__main__":
    sys.exit(main())
