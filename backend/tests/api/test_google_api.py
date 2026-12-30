"""Rotas do Google: cookies, redirecionamentos e limites (RF-019 a RF-021, §4.1 e §6.6)."""

from datetime import timedelta
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi import FastAPI
from httpx import AsyncClient, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import User
from app.api.deps import google_identity
from app.core.config import Settings
from app.ports.identity import GoogleIdentity, IdentityError
from tests.api.conftest import USER_EMAIL, USER_PASSWORD
from tests.factories import DEFAULT_CREATED_AT, make_invite
from tests.fakes.clock import FakeClock
from tests.fakes.identity import FakeGoogleIdentity

AUTH = "/api/v1/auth"
START = f"{AUTH}/google/start"
CALLBACK = f"{AUTH}/google/callback"
PENDING = f"{AUTH}/google/pending"
LINK = f"{AUTH}/google/link"
SIGNUP = f"{AUTH}/google/signup"
COOKIE = "vocab_google_flow"
INVITE = "i" * 43
SUB = "google-sub"
COURSE = {"language": "ko", "cefr_level": "B1"}


@pytest.fixture
def fake_clock() -> FakeClock:
    return FakeClock(DEFAULT_CREATED_AT)


@pytest.fixture
def google(app: FastAPI) -> FakeGoogleIdentity:
    fake = FakeGoogleIdentity(GoogleIdentity(sub=SUB, email=USER_EMAIL))
    app.dependency_overrides[google_identity] = lambda: fake
    return fake


async def _start(client: AsyncClient, **body: Any) -> str:
    response = await client.post(START, json=body)
    assert response.status_code == 200, response.text
    url = response.json()["authorization_url"]
    return parse_qs(urlsplit(url).query)["state"][0]


async def _callback(client: AsyncClient, state: str, **params: str) -> Response:
    # O navegador chega do Google sem Origin.
    response = await client.get(CALLBACK, params={"state": state, "code": "secret-code", **params})
    assert response.status_code == 303
    return response


async def _go(client: AsyncClient, **body: Any) -> Response:
    return await _callback(client, await _start(client, **body))


def _flow_cookie(response: Response) -> str:
    [value] = [v for v in response.headers.get_list("set-cookie") if v.startswith(COOKIE)]
    return value


def _was_deleted(response: Response) -> bool:
    cookie = _flow_cookie(response)
    return "Max-Age=0" in cookie and "Path=/api/v1/auth/google;" in cookie


async def _link_google(db: AsyncSession, user: User, **values: Any) -> None:
    user.google_sub = SUB
    for name, value in values.items():
        setattr(user, name, value)
    await db.commit()


async def test_without_credentials_the_login_is_off(client: AsyncClient) -> None:
    options = await client.get(f"{AUTH}/options")
    start = await client.post(START, json={})
    callback = await client.get(CALLBACK, params={"state": "s", "code": "c"})

    assert options.json() == {"google": False}
    assert (start.status_code, start.json()) == (503, {"detail": {"code": "google_unavailable"}})
    assert (callback.status_code, callback.headers["location"]) == (303, "/login?google=failed")


@pytest.mark.usefixtures("google")
async def test_start_sets_the_flow_cookie(client: AsyncClient, db_session: AsyncSession) -> None:
    await make_invite(db_session, token=INVITE)
    assert (await client.get(f"{AUTH}/options")).json() == {"google": True}

    response = await client.post(START, json={"invite_token": INVITE})

    cookie = _flow_cookie(response)
    value = cookie.removeprefix(f"{COOKIE}=").partition(";")[0]
    assert value.partition(".")[2] == INVITE
    assert "HttpOnly" in cookie
    assert "SameSite=lax" in cookie
    assert "Path=/api/v1/auth/google" in cookie
    assert "Max-Age=600" in cookie
    assert "Secure" not in cookie


@pytest.mark.usefixtures("google")
async def test_cookies_are_secure_when_configured(
    client: AsyncClient, app: FastAPI, test_settings: Settings
) -> None:
    app.state.settings = test_settings.model_copy(update={"session_cookie_secure": True})

    assert "Secure" in _flow_cookie(await client.post(START, json={}))


@pytest.mark.usefixtures("google")
async def test_start_with_invalid_invite(client: AsyncClient) -> None:
    response = await client.post(START, json={"invite_token": INVITE})

    assert (response.status_code, response.json()) == (404, {"detail": {"code": "invite_invalid"}})
    assert "set-cookie" not in response.headers


@pytest.mark.parametrize(
    ("return_to", "location"),
    [
        ("/words?page=2", "/words?page=2"),
        (None, "/"),
        ("https://evil.example", "/"),
        ("//evil.example", "/"),
        ("/\\evil.example", "/"),
        ("/\t/evil.example", "/"),
        ("/login", "/"),
        ("/" + "a" * 600, "/"),
    ],
)
@pytest.mark.usefixtures("google")
async def test_linked_account_enters_and_goes_to_a_safe_path(
    client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    return_to: str | None,
    location: str,
) -> None:
    await _link_google(db_session, user)

    response = await _go(client, return_to=return_to)

    assert response.headers["location"] == location
    assert _was_deleted(response)
    [session] = [
        v for v in response.headers.get_list("set-cookie") if v.startswith("vocab_session=")
    ]
    assert "HttpOnly" in session
    assert f"Max-Age={60 * 86400}" in session
    assert (await client.get(f"{AUTH}/me")).json()["email"] == USER_EMAIL


@pytest.mark.usefixtures("google")
async def test_suspended_account(client: AsyncClient, db_session: AsyncSession, user: User) -> None:
    await _link_google(db_session, user, suspended_at=DEFAULT_CREATED_AT)

    response = await _go(client)

    assert response.headers["location"] == "/login?google=suspended"
    assert _was_deleted(response)
    assert "vocab_session" not in client.cookies


@pytest.mark.usefixtures("google")
async def test_without_invite_and_without_account(client: AsyncClient) -> None:
    response = await _go(client)

    assert response.headers["location"] == "/login?google=no_invite"
    assert _was_deleted(response)


@pytest.mark.usefixtures("google")
async def test_invite_cancelled_on_the_way(client: AsyncClient, db_session: AsyncSession) -> None:
    invite = await make_invite(db_session, token=INVITE)
    state = await _start(client, invite_token=INVITE)
    invite.cancelled_at = DEFAULT_CREATED_AT
    await db_session.commit()

    response = await _callback(client, state)

    assert response.headers["location"] == f"/invite/{INVITE}"
    assert _was_deleted(response)


async def test_failure_goes_back_to_where_the_person_was(
    client: AsyncClient, db_session: AsyncSession, google: FakeGoogleIdentity
) -> None:
    await make_invite(db_session, token=INVITE)
    google.result = IdentityError("http_500")

    from_login = await _go(client)
    from_invite = await _go(client, invite_token=INVITE)

    assert from_login.headers["location"] == "/login?google=failed"
    assert from_invite.headers["location"] == f"/invite/{INVITE}?google=failed"
    assert _was_deleted(from_login)
    assert _was_deleted(from_invite)


@pytest.mark.usefixtures("google")
async def test_wrong_state_keeps_the_cookie_of_the_other_tab(client: AsyncClient) -> None:
    await _start(client)

    response = await _callback(client, "other")

    assert response.headers["location"] == "/login?google=failed"
    assert "set-cookie" not in response.headers


@pytest.mark.parametrize("invite", ["/evil.example", "x" * 42, "%0d%0aX-Evil:1", "a.b"])
@pytest.mark.usefixtures("google")
async def test_malformed_invite_in_the_cookie_never_reaches_the_location(
    client: AsyncClient, invite: str
) -> None:
    client.cookies.set(COOKIE, f"token.{invite}", path="/api/v1/auth/google")

    response = await _callback(client, "state")

    assert response.headers["location"] == "/login?google=failed"


@pytest.mark.usefixtures("google", "user")
async def test_link_flow(client: AsyncClient) -> None:
    response = await _go(client)
    assert response.headers["location"] == "/link-google"
    assert "Max-Age=1800" in _flow_cookie(response)

    pending = await client.get(PENDING)
    assert pending.json() == {"step": "link", "email": USER_EMAIL}

    wrong = await client.post(LINK, json={"password": "wrong"})
    assert (wrong.status_code, wrong.json()) == (401, {"detail": "Invalid password"})
    linked = await client.post(LINK, json={"password": USER_PASSWORD})
    assert linked.status_code == 204
    assert _was_deleted(linked)
    assert (await client.get(f"{AUTH}/me")).status_code == 200

    expired = {"detail": {"code": "google_flow_expired"}}
    for again in (
        await client.get(PENDING),
        await client.post(LINK, json={"password": USER_PASSWORD}),
        await client.post(SIGNUP, json=COURSE),
    ):
        assert (again.status_code, again.json()) == (404, expired)
    assert (await _go(client)).headers["location"] == "/"


@pytest.mark.usefixtures("google")
async def test_link_of_suspended_account(
    client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    user.suspended_at = DEFAULT_CREATED_AT
    await db_session.commit()
    await _go(client)

    response = await client.post(LINK, json={"password": USER_PASSWORD})

    assert response.status_code == 403
    assert response.json() == {"detail": {"code": "account_suspended"}}


@pytest.mark.usefixtures("google", "user")
async def test_link_shares_the_login_rate_limit(client: AsyncClient) -> None:
    await _go(client)
    for _ in range(3):
        await client.post(LINK, json={"password": "wrong"})
    credentials = {"email": USER_EMAIL, "password": "wrong"}
    for _ in range(2):
        assert (await client.post(f"{AUTH}/login", json=credentials)).status_code == 401

    assert (await client.post(LINK, json={"password": USER_PASSWORD})).status_code == 429
    assert (await client.post(f"{AUTH}/login", json=credentials)).status_code == 429


async def test_signup_flow(
    client: AsyncClient, db_session: AsyncSession, google: FakeGoogleIdentity
) -> None:
    invite = await make_invite(db_session, token=INVITE)
    google.result = GoogleIdentity(sub=SUB, email="ana@example.com")

    response = await _go(client, invite_token=INVITE)
    assert response.headers["location"] == f"/invite/{INVITE}?google=ok&step=2"
    assert f".{INVITE};" in _flow_cookie(response)
    pending = await client.get(PENDING)
    assert pending.json() == {"step": "signup", "email": "ana@example.com"}
    await db_session.refresh(invite)
    assert invite.used_accounts == 0

    created = await client.post(SIGNUP, json=COURSE)

    assert created.status_code == 204
    assert _was_deleted(created)
    assert (await client.get(f"{AUTH}/me")).json()["email"] == "ana@example.com"
    await db_session.refresh(invite)
    assert invite.used_accounts == 1


async def test_signup_refusals(
    client: AsyncClient, db_session: AsyncSession, google: FakeGoogleIdentity, fake_clock: FakeClock
) -> None:
    invite = await make_invite(db_session, token=INVITE)
    google.result = GoogleIdentity(sub=SUB, email="ana@example.com")
    await _go(client, invite_token=INVITE)
    other = User(email="ana@example.com", password_hash="x")
    db_session.add(other)
    await db_session.commit()

    taken = await client.post(SIGNUP, json=COURSE)
    await db_session.delete(other)
    invite.cancelled_at = DEFAULT_CREATED_AT
    await db_session.commit()
    cancelled = await client.post(SIGNUP, json=COURSE)
    fake_clock.advance(timedelta(minutes=30))
    expired = await client.post(SIGNUP, json=COURSE)

    assert [(r.status_code, r.json()["detail"]["code"]) for r in (taken, cancelled, expired)] == [
        (409, "email_taken"),
        (404, "invite_invalid"),
        (404, "google_flow_expired"),
    ]
