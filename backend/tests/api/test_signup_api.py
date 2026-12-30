"""Convite, cadastro com senha e interesses (RF-002, RF-003, RN-004, RN-020; critério 2)."""

from datetime import timedelta
from typing import Any

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Invite, User, UserSettings
from tests.api.conftest import USER_EMAIL
from tests.factories import DEFAULT_CREATED_AT, make_invite, set_daily_limit
from tests.fakes.clock import FakeClock

CHECK = "/api/v1/invites/check"
EMAIL_CHECK = "/api/v1/signup/email-check"
SIGNUP = "/api/v1/signup"
INTERESTS = "/api/v1/settings/interests"
ME = "/api/v1/auth/me"
INVITE = "i" * 43
INVALID = {"detail": {"code": "invite_invalid"}}


@pytest.fixture
def fake_clock() -> FakeClock:
    return FakeClock(DEFAULT_CREATED_AT)


async def _signup(client: AsyncClient, **overrides: Any) -> Response:
    body = {
        "invite_token": INVITE,
        "email": "ana@example.com",
        "password": "secret-123",
        "language": "ko",
        "cefr_level": "B1",
        "time_zone": "America/Manaus",
        **overrides,
    }
    return await client.post(SIGNUP, json=body)


async def test_the_four_invalid_invites_answer_the_same(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    tokens = {name: name * 43 for name in "ecux"}
    await make_invite(db_session, token=tokens["e"], expires_at=DEFAULT_CREATED_AT)
    await make_invite(db_session, token=tokens["c"], cancelled_at=DEFAULT_CREATED_AT)
    await make_invite(db_session, token=tokens["u"], used_accounts=1)

    for token in (*tokens.values(), "", "malformed\0"):
        responses = [
            await client.post(CHECK, json={"token": token}),
            await client.post(EMAIL_CHECK, json={"invite_token": token, "email": "a@b.co"}),
            await _signup(client, invite_token=token),
        ]
        assert [(r.status_code, r.json()) for r in responses] == [(404, INVALID)] * 3


async def test_checks_do_not_spend_the_invite_and_signup_opens_the_session(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    invite = await make_invite(db_session, token=INVITE)

    for _ in range(2):
        checked = await client.post(CHECK, json={"token": INVITE})
        email = await client.post(
            EMAIL_CHECK, json={"invite_token": INVITE, "email": "ana@example.com"}
        )
        assert (checked.status_code, email.status_code) == (204, 204)
    await db_session.refresh(invite)
    assert invite.used_accounts == 0

    response = await _signup(client)

    assert response.status_code == 204
    set_cookie = response.headers["set-cookie"]
    assert set_cookie.startswith("vocab_session=")
    assert "HttpOnly" in set_cookie
    assert "SameSite=lax" in set_cookie
    assert f"Max-Age={60 * 86400}" in set_cookie
    assert (await client.get(ME)).json()["email"] == "ana@example.com"
    languages = (await client.get("/api/v1/languages")).json()
    assert languages["active"] == "ko"
    db_session.expire_all()
    assert (await client.post(CHECK, json={"token": INVITE})).status_code == 404


@pytest.mark.parametrize(
    ("overrides", "status", "code"),
    [
        ({"email": USER_EMAIL.upper()}, 409, "email_taken"),
        ({"email": "no-at-sign"}, 422, "invalid_email"),
        ({"email": "a" * 400 + "@example.com"}, 422, "invalid_email"),
        ({"password": "short"}, 422, "password_too_short"),
    ],
)
async def test_signup_errors_do_not_spend_the_invite(
    client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    overrides: dict[str, Any],
    status: int,
    code: str,
) -> None:
    invite = await make_invite(db_session, token=INVITE)
    await db_session.commit()

    response = await _signup(client, **overrides)

    assert (response.status_code, response.json()) == (status, {"detail": {"code": code}})
    assert "set-cookie" not in response.headers
    await db_session.refresh(invite)
    assert invite.used_accounts == 0
    if "email" in overrides:
        checked = await client.post(
            EMAIL_CHECK, json={"invite_token": INVITE, "email": overrides["email"]}
        )
        assert (checked.status_code, checked.json()) == (status, {"detail": {"code": code}})


async def test_refused_signup_never_echoes_the_password(client: AsyncClient) -> None:
    response = await _signup(client, password="p4ss" * 300)

    assert response.status_code == 422
    assert "p4ss" not in response.text


async def test_signup_routes_share_one_rate_limit(client: AsyncClient) -> None:
    calls: list[tuple[str, dict[str, Any]]] = [
        (CHECK, {"token": INVITE}),
        (EMAIL_CHECK, {"invite_token": INVITE, "email": "a@b.co"}),
        (SIGNUP, {}),
        ("/api/v1/auth/google/start", {}),
        ("/api/v1/auth/google/signup", {"language": "en", "cefr_level": "A1"}),
    ]
    for _ in range(4):
        for path, body in calls:
            assert (await client.post(path, json=body)).status_code != 429

    for path, body in calls:
        assert (await client.post(path, json=body)).status_code == 429
    # O login tem contador próprio.
    login = await client.post("/api/v1/auth/login", json={"email": "a@b.co", "password": "x"})
    assert login.status_code == 401


@pytest.mark.parametrize(
    "path",
    [
        CHECK,
        EMAIL_CHECK,
        SIGNUP,
        "/api/v1/auth/google/start",
        "/api/v1/auth/google/link",
        "/api/v1/auth/google/signup",
    ],
)
async def test_post_without_origin_is_refused(client: AsyncClient, path: str) -> None:
    del client.headers["Origin"]
    assert (await client.post(path, json={})).status_code == 403


async def test_interests_require_a_session(client: AsyncClient) -> None:
    response = await client.put(INTERESTS, json={"topics": [], "text": None})
    assert response.status_code == 401


async def test_interests_change_only_the_own_account_and_nothing_else(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, other_user: User
) -> None:
    db_session.add(UserSettings(user_id=other_user.id, interests="theirs"))
    await set_daily_limit(db_session, user, "0.35")

    response = await auth_client.put(
        INTERESTS, json={"topics": ["music", "travel", "music"], "text": " hiking "}
    )

    assert response.status_code == 204
    rows = {
        row.user_id: row
        for row in await db_session.scalars(
            select(UserSettings).execution_options(populate_existing=True)
        )
    }
    mine, theirs = rows[user.id], rows[other_user.id]
    assert (mine.interests, mine.interest_topics) == ("hiking", ["travel", "music"])
    assert str(mine.daily_cost_limit_usd) == "0.35"
    assert (theirs.interests, theirs.interest_topics) == ("theirs", [])

    cleared = await auth_client.put(INTERESTS, json={"topics": [], "text": ""})
    assert cleared.status_code == 204
    db_session.expire_all()
    settings = (await auth_client.get("/api/v1/settings")).json()
    assert (settings["interests"], settings["interest_topics"]) == (None, [])


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"topics": ["unknown"], "text": None}, "invalid_interest_topic"),
        ({"topics": [], "text": "x" * 501}, "too_long"),
    ],
)
async def test_interests_validation(
    auth_client: AsyncClient, body: dict[str, Any], code: str
) -> None:
    response = await auth_client.put(INTERESTS, json=body)

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == code


async def test_signup_after_the_invite_expired(
    client: AsyncClient, db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    await make_invite(db_session, token=INVITE)
    fake_clock.advance(timedelta(days=7))

    response = await _signup(client)

    assert (response.status_code, response.json()) == (404, INVALID)
    assert await db_session.scalar(select(Invite.used_accounts)) == 0
