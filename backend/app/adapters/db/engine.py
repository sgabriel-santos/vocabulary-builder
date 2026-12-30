"""Criação do engine async e da fábrica de sessões."""

from typing import Any

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import Settings

# O banco desiste antes do app (10 s), para o motivo ficar registrado no servidor.
STATEMENT_TIMEOUT_MS = 8_000
LOCK_TIMEOUT_MS = 5_000
# Acima dos 39 s da prática, que mantém aberta a transação da autenticação.
IDLE_IN_TRANSACTION_TIMEOUT_MS = 60_000
POOL_TIMEOUT_SECONDS = 5


def build_engine(settings: Settings, *, request_limits: bool = False) -> AsyncEngine:
    """`request_limits` é só da API: lotes do worker e da CLI podem passar desses prazos."""
    options: dict[str, Any] = {}
    if request_limits:
        server_settings = {
            "statement_timeout": STATEMENT_TIMEOUT_MS,
            "lock_timeout": LOCK_TIMEOUT_MS,
            "idle_in_transaction_session_timeout": IDLE_IN_TRANSACTION_TIMEOUT_MS,
        }
        options["pool_timeout"] = POOL_TIMEOUT_SECONDS
        options["connect_args"] = {
            "options": " ".join(f"-c {name}={value}" for name, value in server_settings.items())
        }
    # hide_parameters: os valores das consultas são frases e termos do usuário.
    return create_async_engine(
        settings.database_url, pool_pre_ping=True, hide_parameters=True, **options
    )


def build_sessionmaker(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)
