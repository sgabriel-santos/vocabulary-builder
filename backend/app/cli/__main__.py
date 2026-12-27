"""CLI administrativa: `python -m app.cli <comando>`.

- create-user <email>: cria um usuário (senha via prompt, nunca por argumento).
- seed-dev: cria o usuário de desenvolvimento (idempotente; recusado em produção).
- reenrich-legacy [--language ko] [--dry-run]: enfileira os termos enriquecidos com um prompt
  antigo: sem idioma, os do prompt v1 (RF-019 da E3); com idioma, só os daquele idioma fora da
  versão atual do prompt (FRD da F-21, §12).
- generate-vapid-keys --out <arquivo>: grava a chave privada do Web Push e imprime a pública.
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
from app.adapters.push.web_push import generate_vapid_keys
from app.adapters.security.argon2_hasher import Argon2PasswordHasher
from app.application.auth.create_user import create_user
from app.application.auth.errors import InvalidUserInput, UserAlreadyExists
from app.application.enrichment.reenrich_legacy import enqueue_legacy, estimate_legacy
from app.application.languages.profile import ensure_default_language
from app.core.config import Settings, get_settings
from app.domain.auth import normalize_email
from app.domain.languages import LANGUAGES, Language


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
    args = parser.parse_args(argv)

    if args.command == "generate-vapid-keys":
        return cmd_generate_vapid_keys(args.out)
    settings = get_settings()
    if args.command == "create-user":
        return cmd_create_user(settings, args.email)
    if args.command == "reenrich-legacy":
        return cmd_reenrich_legacy(settings, dry_run=args.dry_run, language=args.language)
    return cmd_seed_dev(settings)


if __name__ == "__main__":
    sys.exit(main())
