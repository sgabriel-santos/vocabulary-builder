"""Retornos e ligações simultâneos do Google, em sessões reais (§5.4, §6.6)."""

import asyncio
from collections.abc import AsyncIterator
from datetime import timedelta

import pytest_asyncio
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.adapters.db.models import GoogleFlow, User, UserSession
from app.application.auth.dto import LoginResult
from app.application.auth.google import GoogleReturn, finish_google_login, link_google
from app.domain.google_login import GoogleOutcome
from app.ports.identity import GoogleIdentity
from tests.factories import DEFAULT_CREATED_AT, make_google_flow
from tests.fakes.clock import FakeClock
from tests.fakes.identity import FakeGoogleIdentity
from tests.fakes.password_hasher import FakePasswordHasher

EMAIL = "google-concurrency@example.com"
SUB = "google-concurrency-sub"
TOKEN = "google-concurrency-flow"
PASSWORD = "secret-123"
TTL = timedelta(days=1)
clock = FakeClock(DEFAULT_CREATED_AT)

type Sessions = async_sessionmaker[AsyncSession]


@pytest_asyncio.fixture
async def sessions(engine: AsyncEngine) -> AsyncIterator[Sessions]:
    """Linhas commitadas de verdade, apagadas no fim."""
    sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
    try:
        yield sessionmaker
    finally:
        async with sessionmaker() as db:
            await db.execute(delete(User).where(User.email == EMAIL))
            await db.execute(delete(GoogleFlow))
            await db.commit()


async def _session_count(sessions: Sessions) -> int:
    async with sessions() as db:
        query = select(func.count()).select_from(UserSession).join(User).where(User.email == EMAIL)
        return await db.scalar(query) or 0


async def test_two_links_at_once_open_one_session(sessions: Sessions) -> None:
    async with sessions() as db:
        db.add(User(email=EMAIL, password_hash=FakePasswordHasher().hash(PASSWORD)))
        await make_google_flow(db, token=TOKEN, state=None, google_sub=SUB, email=EMAIL)
        await db.commit()

    async def _link() -> LoginResult:
        async with sessions() as db:
            return await link_google(
                db, FakePasswordHasher(), clock, flow_token=TOKEN, password=PASSWORD, ttl=TTL
            )

    results = await asyncio.gather(_link(), _link(), return_exceptions=True)

    assert sorted(type(r).__name__ for r in results) == ["GoogleFlowExpired", "LoginResult"]
    assert await _session_count(sessions) == 1
    async with sessions() as db:
        assert await db.scalar(select(User.google_sub).where(User.email == EMAIL)) == SUB


async def test_the_same_return_twice_at_once_exchanges_the_code_once(sessions: Sessions) -> None:
    async with sessions() as db:
        db.add(User(email=EMAIL, google_sub=SUB))
        await make_google_flow(db, token=TOKEN, state="state")
        await db.commit()
    google = FakeGoogleIdentity(GoogleIdentity(sub=SUB, email=EMAIL))

    async def _finish() -> GoogleReturn:
        async with sessions() as db:
            return await finish_google_login(
                db,
                clock,
                google,
                flow_token=TOKEN,
                state="state",
                code="code",
                error=None,
                ttl=TTL,
            )

    results = await asyncio.gather(_finish(), _finish())

    assert sorted(r.outcome for r in results) == [GoogleOutcome.FAILED, GoogleOutcome.LOGGED_IN]
    assert len(google.exchanges) == 1
    assert await _session_count(sessions) == 1
