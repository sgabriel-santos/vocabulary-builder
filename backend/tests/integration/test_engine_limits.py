"""Limites do banco na API (F-27, §3.2 do blueprint)."""

from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from sqlalchemy import delete, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from app.adapters.db import engine as engine_module
from app.adapters.db.models import User
from app.core.config import Settings


class _Settings(Settings):
    url: str

    @property
    def database_url(self) -> str:  # type: ignore[override]
        return self.url


@pytest.fixture
def settings(postgres_url: str, monkeypatch: pytest.MonkeyPatch) -> Settings:
    monkeypatch.setattr(engine_module, "STATEMENT_TIMEOUT_MS", 500)
    monkeypatch.setattr(engine_module, "LOCK_TIMEOUT_MS", 200)
    monkeypatch.setattr(engine_module, "IDLE_IN_TRANSACTION_TIMEOUT_MS", 300)
    return _Settings(url=postgres_url)


@pytest_asyncio.fixture
async def limited(settings: Settings) -> AsyncIterator[AsyncEngine]:
    engine = engine_module.build_engine(settings, request_limits=True)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def unlimited(settings: Settings) -> AsyncIterator[AsyncEngine]:
    engine = engine_module.build_engine(settings)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def committed_user_id(engine: AsyncEngine) -> AsyncIterator[object]:
    sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
    async with sessionmaker() as db:
        user = User(email="engine-limits@example.com", password_hash="x")
        db.add(user)
        await db.commit()
    yield user.id
    async with sessionmaker() as db:
        await db.execute(delete(User).where(User.id == user.id))
        await db.commit()


async def _settings_of(engine: AsyncEngine) -> list[str]:
    async with engine.connect() as conn:
        return [
            (await conn.execute(text(f"SHOW {name}"))).scalar_one()
            for name in (
                "statement_timeout",
                "lock_timeout",
                "idle_in_transaction_session_timeout",
            )
        ]


async def test_limits_apply_only_when_requested(
    limited: AsyncEngine, unlimited: AsyncEngine
) -> None:
    assert await _settings_of(limited) == ["500ms", "200ms", "300ms"]
    assert await _settings_of(unlimited) == ["0", "0", "0"]
    async with unlimited.connect() as conn:
        await conn.execute(text("SELECT pg_sleep(0.7)"))


async def test_slow_statement_is_cancelled_without_leaking_parameters(limited: AsyncEngine) -> None:
    async with limited.connect() as conn:
        with pytest.raises(DBAPIError, match="statement timeout") as error:
            await conn.execute(
                text("SELECT pg_sleep(5), CAST(:sentence AS text)"),
                {"sentence": "a private sentence"},
            )
    assert "a private sentence" not in str(error.value)


async def test_locked_row_fails_within_the_lock_timeout(
    engine: AsyncEngine, limited: AsyncEngine, committed_user_id: object
) -> None:
    query = select(User.id).where(User.id == committed_user_id).with_for_update()
    async with engine.connect() as holder:
        await holder.execute(query)
        async with limited.connect() as conn:
            with pytest.raises(DBAPIError, match="lock timeout"):
                await conn.execute(query)
