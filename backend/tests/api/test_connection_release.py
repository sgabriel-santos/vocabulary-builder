"""A conexão do banco volta ao pool antes do envio da resposta (F-27, D5)."""

import asyncio
from collections.abc import AsyncIterator

import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine
from starlette.types import Message, Scope

from app.adapters.db.models import User
from app.core.config import Settings
from app.core.container import get_password_hasher
from app.main import create_app
from tests.api.conftest import API_ORIGIN, USER_PASSWORD
from tests.factories import make_user_language
from tests.fakes.password_hasher import FakePasswordHasher

_EMAIL = "connection-release@example.com"


@pytest_asyncio.fixture
async def single_connection_app(
    test_settings: Settings, engine: AsyncEngine, postgres_url: str
) -> AsyncIterator[FastAPI]:
    async with async_sessionmaker(engine, expire_on_commit=False)() as db:
        user = User(email=_EMAIL, password_hash=FakePasswordHasher().hash(USER_PASSWORD))
        db.add(user)
        await db.flush()
        await make_user_language(db, user)
        await db.commit()

    single = create_async_engine(postgres_url, pool_size=1, max_overflow=0, pool_timeout=2)
    app = create_app(test_settings)
    app.state.sessionmaker = async_sessionmaker(single, expire_on_commit=False)
    app.dependency_overrides[get_password_hasher] = FakePasswordHasher
    try:
        yield app
    finally:
        await single.dispose()
        async with async_sessionmaker(engine)() as db:
            await db.execute(delete(User).where(User.email == _EMAIL))
            await db.commit()


async def test_unread_response_does_not_hold_the_connection(
    single_connection_app: FastAPI,
) -> None:
    async with AsyncClient(
        transport=ASGITransport(app=single_connection_app),
        base_url=API_ORIGIN,
        headers={"Origin": API_ORIGIN},
    ) as client:
        login = await client.post(
            "/api/v1/auth/login", json={"email": _EMAIL, "password": USER_PASSWORD}
        )
        assert login.status_code == 204
        cookie = "; ".join(f"{name}={value}" for name, value in client.cookies.items())

        sending, release = asyncio.Event(), asyncio.Event()
        request_sent = False

        async def receive() -> Message:
            nonlocal request_sent
            if not request_sent:
                request_sent = True
                return {"type": "http.request", "body": b"", "more_body": False}
            await release.wait()
            return {"type": "http.disconnect"}

        async def send(message: Message) -> None:
            if message["type"] == "http.response.body":
                sending.set()
                await release.wait()

        scope: Scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": "/api/v1/auth/me",
            "raw_path": b"/api/v1/auth/me",
            "query_string": b"",
            "root_path": "",
            "headers": [(b"host", b"localhost:8000"), (b"cookie", cookie.encode())],
            "client": ("127.0.0.1", 50000),
            "server": ("localhost", 8000),
        }
        stalled = asyncio.create_task(single_connection_app(scope, receive, send))
        try:
            await asyncio.wait_for(sending.wait(), timeout=5)
            other = await asyncio.wait_for(client.get("/api/v1/auth/me"), timeout=5)
            assert other.status_code == 200
        finally:
            release.set()
            await asyncio.wait_for(stalled, timeout=5)
