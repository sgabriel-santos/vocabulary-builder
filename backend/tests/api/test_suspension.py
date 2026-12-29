"""Conta suspensa: sessões encerradas e login recusado (RF-012, RN-012)."""

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import User
from app.application.accounts.suspend import reactivate_account, suspend_account
from tests.api.conftest import API_ORIGIN, USER_EMAIL, USER_PASSWORD
from tests.factories import make_term
from tests.fakes.clock import FakeClock

LOGIN = "/api/v1/auth/login"
ME = "/api/v1/auth/me"


async def _login(client: AsyncClient, password: str = USER_PASSWORD) -> int:
    response = await client.post(LOGIN, json={"email": USER_EMAIL, "password": password})
    return response.status_code


async def test_every_device_is_signed_out_on_the_next_request(
    app: FastAPI,
    auth_client: AsyncClient,
    user: User,
    db_session: AsyncSession,
    fake_clock: FakeClock,
) -> None:
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url=API_ORIGIN, headers={"Origin": API_ORIGIN}
    ) as other_device:
        assert await _login(other_device) == 204

        await suspend_account(db_session, fake_clock, user.email)

        assert (await auth_client.get(ME)).status_code == 401
        assert (await other_device.get(ME)).status_code == 401


async def test_only_the_right_password_reveals_the_suspension(
    client: AsyncClient, user: User, db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    await suspend_account(db_session, fake_clock, user.email)

    wrong = await client.post(LOGIN, json={"email": USER_EMAIL, "password": "wrong-password"})
    assert (wrong.status_code, wrong.json()) == (401, {"detail": "Invalid email or password"})

    right = await client.post(LOGIN, json={"email": USER_EMAIL, "password": USER_PASSWORD})
    assert (right.status_code, right.json()) == (403, {"detail": {"code": "account_suspended"}})
    assert "set-cookie" not in right.headers


async def test_reactivated_account_signs_in_and_sees_the_same_data(
    client: AsyncClient, user: User, db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    await make_term(db_session, user, "give up")
    await suspend_account(db_session, fake_clock, user.email)
    await reactivate_account(db_session, fake_clock, user.email)

    assert await _login(client) == 204
    items = (await client.get("/api/v1/terms")).json()["items"]
    assert [item["text"] for item in items] == ["give up"]
