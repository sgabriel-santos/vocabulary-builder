"""API dos lembretes (RF-003, RF-010, RN-011 a RN-013; critérios 6 e 8 do FRD)."""

import asyncio
import base64
import uuid
from collections.abc import AsyncIterator
from datetime import datetime, time, timedelta
from typing import Any

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker
from structlog.testing import capture_logs

from app.adapters.db.models import PushDevice, ReminderPreferences, User, UserSession
from app.application.reminders import preferences
from app.application.reminders.preferences import record_offer
from app.domain.enrichment import BUSINESS_TZ
from app.domain.reminders import OfferKind
from tests.api.conftest import API_ORIGIN, USER_EMAIL, USER_PASSWORD
from tests.factories import make_study_day, make_term
from tests.fakes.clock import FakeClock

REMINDERS = "/api/v1/reminders"
OFFERS = f"{REMINDERS}/offers"
DEVICE = f"{REMINDERS}/device"
SETTINGS = "/api/v1/settings"


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


P256DH = _b64(b"\x04" + b"\x01" * 64)
AUTH = _b64(b"\x02" * 16)
ENDPOINT = "https://fcm.googleapis.com/fcm/send/device-one"
NEW_ENDPOINT = "https://fcm.googleapis.com/fcm/send/device-two"


def _device(endpoint: str = ENDPOINT, *, activate: bool = True) -> dict[str, Any]:
    return {"endpoint": endpoint, "p256dh": P256DH, "auth": AUTH, "activate": activate}


def _settings_body(**overrides: Any) -> dict[str, Any]:
    return {
        "language": {
            "language": "en",
            "cefr_level": "B2",
            "new_cards_per_day": 10,
            "reviews_per_day": 100,
        },
        "interests": None,
        "daily_cost_limit_usd": "0.50",
        "desired_retention": "0.90",
        "mastered_stability_days": 60,
        "leech_lapses": 5,
    } | overrides


def _at(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 1, day, hour, minute, tzinfo=BUSINESS_TZ)


@pytest.fixture
def fake_clock() -> FakeClock:
    return FakeClock(_at(10, 12))


async def _preferences(db: AsyncSession, user: User) -> ReminderPreferences:
    return (
        await db.scalars(
            select(ReminderPreferences)
            .where(ReminderPreferences.user_id == user.id)
            .execution_options(populate_existing=True)
        )
    ).one()


async def _devices(db: AsyncSession) -> list[tuple[uuid.UUID, str]]:
    rows = await db.execute(
        select(UserSession.user_id, PushDevice.endpoint).join(
            PushDevice, PushDevice.session_id == UserSession.id
        )
    )
    return sorted((user_id, endpoint) for user_id, endpoint in rows)


async def test_default_state_without_saved_preferences(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    response = await auth_client.get(REMINDERS)

    assert response.status_code == 200
    assert response.json() == {
        "status": "never",
        "reminder_time": "19:00",
        "offer": "first",
        "first_word_available": True,
        "next_reminder": "today",
        "time_zone": "America/Sao_Paulo",
        "vapid_public_key": None,
    }
    assert await db_session.scalar(select(ReminderPreferences.user_id)) is None


async def test_first_word_is_unavailable_with_terms(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    await make_term(db_session, user, "give up")

    assert (await auth_client.get(REMINDERS)).json()["first_word_available"] is False


async def test_first_word_is_unavailable_after_studying(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    await make_study_day(db_session, user, _at(9, 12).date())

    assert (await auth_client.get(REMINDERS)).json()["first_word_available"] is False


async def test_next_reminder_is_tomorrow_after_the_time(
    auth_client: AsyncClient, fake_clock: FakeClock
) -> None:
    fake_clock.advance(timedelta(hours=7))  # 19:00

    assert (await auth_client.get(REMINDERS)).json()["next_reminder"] == "tomorrow"


async def test_activate_turns_on_and_is_idempotent(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    first = await auth_client.put(DEVICE, json=_device())
    activated_at = fake_clock.now()
    fake_clock.advance(timedelta(hours=1))
    again = await auth_client.put(DEVICE, json=_device())

    assert first.status_code == again.status_code == 200
    assert again.json()["status"] == "on"
    assert again.json()["offer"] is None
    row = await _preferences(db_session, user)
    assert (row.activated_at, row.schedule_updated_at) == (activated_at, activated_at)
    assert await _devices(db_session) == [(user.id, ENDPOINT)]


async def test_register_without_activate_keeps_it_off(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    response = await auth_client.put(DEVICE, json=_device(activate=False))

    assert response.json()["status"] == "never"
    assert await _devices(db_session) == [(user.id, ENDPOINT)]


async def test_reactivation_updates_the_activation(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    await auth_client.put(DEVICE, json=_device())
    off = await auth_client.put(SETTINGS, json=_settings_body(reminders_enabled=False))
    assert off.json()["reminders_enabled"] is False
    assert (await auth_client.get(REMINDERS)).json()["status"] == "off"
    fake_clock.advance(timedelta(days=2))

    await auth_client.put(DEVICE, json=_device())

    row = await _preferences(db_session, user)
    assert row.enabled
    assert (row.activated_at, row.schedule_updated_at) == (fake_clock.now(), fake_clock.now())


async def test_settings_change_time_and_keep_it_without_the_fields(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    on = await auth_client.put(
        SETTINGS, json=_settings_body(reminders_enabled=True, reminder_time="08:30")
    )
    activated_at = fake_clock.now()
    fake_clock.advance(timedelta(hours=1))
    kept = await auth_client.put(SETTINGS, json=_settings_body())

    assert on.status_code == kept.status_code == 200
    assert (kept.json()["reminders_enabled"], kept.json()["reminder_time"]) == (True, "08:30")
    row = await _preferences(db_session, user)
    assert (row.activated_at, row.schedule_updated_at) == (activated_at, activated_at)

    changed = await auth_client.put(SETTINGS, json=_settings_body(reminder_time="21:00"))

    assert changed.json()["reminder_time"] == "21:00"
    row = await _preferences(db_session, user)
    assert row.reminder_time == time(21)
    assert (row.activated_at, row.schedule_updated_at) == (activated_at, fake_clock.now())


async def test_settings_show_the_defaults(auth_client: AsyncClient) -> None:
    body = (await auth_client.get(SETTINGS)).json()

    assert (body["reminders_enabled"], body["reminder_time"]) == (False, "19:00")


@pytest.mark.parametrize("value", ["05:30", "19:15", "21:30", "9:00", "19:00:00"])
async def test_time_outside_the_pattern_is_rejected(auth_client: AsyncClient, value: str) -> None:
    response = await auth_client.put(SETTINGS, json=_settings_body(reminder_time=value))

    assert response.status_code == 422


async def test_offers_only_count_in_order(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    early = await auth_client.post(OFFERS, json={"offer": "second"})
    assert early.json()["offer"] == "first"

    shown = await auth_client.post(OFFERS, json={"offer": "first"})
    first_at = fake_clock.now()
    fake_clock.advance(timedelta(days=3))
    repeated = await auth_client.post(OFFERS, json={"offer": "first"})

    assert shown.json()["offer"] is None
    assert repeated.status_code == 200
    row = await _preferences(db_session, user)
    assert (row.offers_count, row.last_offer_at) == (1, first_at)

    for day in (10, 11, 12):
        await make_study_day(db_session, user, _at(day, 12).date())
    assert (await auth_client.get(REMINDERS)).json()["offer"] == "second"
    await auth_client.post(OFFERS, json={"offer": "second"})
    assert (await _preferences(db_session, user)).offers_count == 2


@pytest_asyncio.fixture
async def committed_user(engine: AsyncEngine) -> AsyncIterator[User]:
    sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
    async with sessionmaker() as db:
        user = User(email="reminder-offers@example.com", password_hash="x")
        db.add(user)
        await db.commit()
    try:
        yield user
    finally:
        async with sessionmaker() as db:
            await db.execute(delete(User).where(User.id == user.id))
            await db.commit()


async def test_two_concurrent_offers_count_once(engine: AsyncEngine, committed_user: User) -> None:
    sessionmaker = async_sessionmaker(engine, expire_on_commit=False)

    async def _offer() -> None:
        async with sessionmaker() as db:
            await record_offer(db, committed_user.id, OfferKind.FIRST, _at(10, 12), BUSINESS_TZ)

    await asyncio.gather(_offer(), _offer())

    async with sessionmaker() as db:
        assert (await _preferences(db, committed_user)).offers_count == 1


async def test_same_endpoint_moves_to_the_other_account(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, other_user: User
) -> None:
    await auth_client.put(DEVICE, json=_device())
    await auth_client.post(
        "/api/v1/auth/login", json={"email": other_user.email, "password": USER_PASSWORD}
    )

    response = await auth_client.put(DEVICE, json=_device())

    assert response.status_code == 200
    assert await _devices(db_session) == [(other_user.id, ENDPOINT)]


async def test_renewed_registration_replaces_the_session_one(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    await auth_client.put(DEVICE, json=_device())
    await auth_client.put(DEVICE, json=_device(NEW_ENDPOINT))

    assert await _devices(db_session) == [(user.id, NEW_ENDPOINT)]


async def test_each_login_keeps_its_device_and_logout_removes_it(
    app: Any, auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    await auth_client.put(DEVICE, json=_device())
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url=API_ORIGIN, headers={"Origin": API_ORIGIN}
    ) as phone:
        await phone.post(
            "/api/v1/auth/login", json={"email": USER_EMAIL, "password": USER_PASSWORD}
        )
        await phone.put(DEVICE, json=_device(NEW_ENDPOINT))

        await auth_client.post("/api/v1/auth/logout")

    assert await _devices(db_session) == [(user.id, NEW_ENDPOINT)]


async def test_invalid_subscription_is_rejected_and_only_the_host_is_logged(
    auth_client: AsyncClient, db_session: AsyncSession
) -> None:
    endpoint = "https://evil.example.com/secret-path"

    with capture_logs() as logs:
        response = await auth_client.put(DEVICE, json=_device(endpoint))

    assert response.status_code == 422
    assert response.json() == {"detail": {"code": "invalid_push_subscription"}}
    assert "secret-path" not in str(logs)
    assert any(log.get("service") == "evil.example.com" for log in logs)
    assert await _devices(db_session) == []
    assert await db_session.scalar(select(ReminderPreferences.user_id)) is None


async def test_database_error_does_not_carry_the_endpoint(db_session: AsyncSession) -> None:
    # Sessão inexistente: o banco recusa o registro (chave estrangeira).
    with pytest.raises(preferences.DeviceRegistrationFailed) as caught:
        await preferences.register_device(
            db_session,
            uuid.uuid4(),
            uuid.uuid4(),
            _at(10, 12),
            BUSINESS_TZ,
            endpoint=ENDPOINT,
            p256dh=P256DH,
            auth=AUTH,
            activate=True,
        )

    assert str(caught.value) == "IntegrityError"
    assert caught.value.__suppress_context__


@pytest.mark.parametrize("field", ["auth", "activate"])
async def test_malformed_body_is_not_echoed(auth_client: AsyncClient, field: str) -> None:
    body = _device()
    del body[field]

    response = await auth_client.put(DEVICE, json=body)

    assert response.status_code == 422
    (error,) = response.json()["detail"]
    assert error["loc"] == ["body", field]
    assert error.keys() == {"type", "loc", "msg"}


async def test_too_long_endpoint_is_not_echoed(auth_client: AsyncClient) -> None:
    response = await auth_client.put(DEVICE, json=_device(ENDPOINT + "x" * 10_000))

    assert response.status_code == 422
    assert "device-one" not in response.text
    assert P256DH not in response.text


async def test_responses_never_carry_the_endpoint(auth_client: AsyncClient) -> None:
    responses: list[Response] = [
        await auth_client.put(DEVICE, json=_device()),
        await auth_client.get(REMINDERS),
        await auth_client.post(OFFERS, json={"offer": "first"}),
        await auth_client.get(SETTINGS),
    ]

    for response in responses:
        assert "device-one" not in response.text
        assert P256DH not in response.text


@pytest.mark.parametrize(
    ("method", "url", "body"),
    [
        ("GET", REMINDERS, None),
        ("POST", OFFERS, {"offer": "first"}),
        ("PUT", DEVICE, _device()),
    ],
)
async def test_requires_a_session(
    client: AsyncClient, method: str, url: str, body: dict[str, Any] | None
) -> None:
    assert (await client.request(method, url, json=body)).status_code == 401


@pytest.mark.parametrize(
    ("method", "url", "body"), [("POST", OFFERS, {"offer": "first"}), ("PUT", DEVICE, _device())]
)
async def test_changes_require_the_origin(
    auth_client: AsyncClient, method: str, url: str, body: dict[str, Any]
) -> None:
    del auth_client.headers["Origin"]

    assert (await auth_client.request(method, url, json=body)).status_code == 403
