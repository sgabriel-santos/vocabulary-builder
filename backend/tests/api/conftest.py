from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import User
from app.core.config import Settings
from app.core.container import (
    get_clock,
    get_db_session,
    get_password_hasher,
    get_session_factory,
)
from app.main import create_app
from tests.factories import make_user_language, single_session_factory
from tests.fakes.clock import FakeClock
from tests.fakes.password_hasher import FakePasswordHasher

USER_EMAIL = "user@example.com"
USER_PASSWORD = "correct-password-123"
API_ORIGIN = "http://localhost:8000"


@pytest.fixture
def app(test_settings: Settings, db_session: AsyncSession, fake_clock: FakeClock) -> FastAPI:
    app = create_app(test_settings)

    async def _db_session() -> AsyncIterator[AsyncSession]:
        yield db_session

    app.dependency_overrides[get_db_session] = _db_session
    # Sessões próprias dos casos de uso (envio da prática) também na transação do teste.
    app.dependency_overrides[get_session_factory] = lambda: single_session_factory(db_session)
    app.dependency_overrides[get_password_hasher] = FakePasswordHasher
    app.dependency_overrides[get_clock] = lambda: fake_clock
    return app


@pytest_asyncio.fixture
async def client(app: FastAPI, test_settings: Settings) -> AsyncIterator[AsyncClient]:
    # O ASGITransport não roda o lifespan (a sessão de banco vem do override)
    # e o httpx não envia Origin sozinho.
    assert API_ORIGIN in test_settings.allowed_origins
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url=API_ORIGIN, headers={"Origin": API_ORIGIN}
    ) as client:
        yield client


@pytest_asyncio.fixture
async def user(db_session: AsyncSession) -> User:
    user = User(email=USER_EMAIL, password_hash=FakePasswordHasher().hash(USER_PASSWORD))
    db_session.add(user)
    await db_session.flush()
    await make_user_language(db_session, user)
    return user


@pytest_asyncio.fixture
async def other_user(db_session: AsyncSession) -> User:
    other = User(email="other@example.com", password_hash=FakePasswordHasher().hash(USER_PASSWORD))
    db_session.add(other)
    await db_session.flush()
    await make_user_language(db_session, other)
    return other


@pytest_asyncio.fixture
async def auth_client(client: AsyncClient, user: User) -> AsyncClient:
    """Cliente com a sessão de `user` já aberta."""
    response = await client.post(
        "/api/v1/auth/login", json={"email": USER_EMAIL, "password": USER_PASSWORD}
    )
    assert response.status_code == 204
    return client
