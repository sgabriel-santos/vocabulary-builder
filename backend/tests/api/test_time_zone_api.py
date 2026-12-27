"""API do fuso da conta (F-26: RF-001, RN-002; critério 3 do FRD)."""

from datetime import datetime
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import User
from app.domain.enrichment import BUSINESS_TZ
from tests.factories import make_reminder_preferences
from tests.fakes.clock import FakeClock

TIME_ZONE = "/api/v1/time-zone"
REMINDERS = "/api/v1/reminders"


@pytest.fixture
def fake_clock() -> FakeClock:
    return FakeClock(datetime(2026, 1, 10, 19, 30, tzinfo=BUSINESS_TZ))


def _report(time_zone: str, device: str = "phone") -> dict[str, Any]:
    return {"time_zone": time_zone, "device": device}


async def _put(client: AsyncClient, time_zone: str, device: str = "phone") -> dict[str, Any]:
    response = await client.put(TIME_ZONE, json=_report(time_zone, device))
    assert response.status_code == 200
    body: dict[str, Any] = response.json()
    return body


async def _stored(db: AsyncSession, user: User) -> str | None:
    await db.refresh(user)
    return user.time_zone


async def test_phone_defines_and_replaces(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    assert await _put(auth_client, "America/Manaus") == {
        "time_zone": "America/Manaus",
        "changed": True,
    }
    assert await _put(auth_client, "Asia/Seoul") == {"time_zone": "Asia/Seoul", "changed": True}
    assert await _stored(db_session, user) == "Asia/Seoul"


async def test_computer_only_defines(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    assert (await _put(auth_client, "America/Manaus", "computer"))["changed"]

    assert await _put(auth_client, "Asia/Seoul", "computer") == {
        "time_zone": "America/Manaus",
        "changed": False,
    }
    assert await _stored(db_session, user) == "America/Manaus"


async def test_unknown_region_changes_nothing(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    assert await _put(auth_client, "../etc/passwd") == {
        "time_zone": "America/Sao_Paulo",
        "changed": False,
    }
    assert await _stored(db_session, user) is None


@pytest.mark.parametrize(
    "body",
    [
        _report("a" * 65),
        _report(""),
        _report("America/Manaus", "tv"),
        {"time_zone": "America/Manaus"},
    ],
)
async def test_malformed_body_is_rejected(auth_client: AsyncClient, body: dict[str, Any]) -> None:
    assert (await auth_client.put(TIME_ZONE, json=body)).status_code == 422


async def test_requires_a_session(client: AsyncClient) -> None:
    response = await client.put(TIME_ZONE, json=_report("America/Manaus"))

    assert response.status_code == 401


async def test_requires_the_origin(auth_client: AsyncClient) -> None:
    del auth_client.headers["Origin"]

    response = await auth_client.put(TIME_ZONE, json=_report("America/Manaus"))

    assert response.status_code == 403


async def test_reminders_follow_the_zone_and_keep_the_time(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    await make_reminder_preferences(db_session, user)
    before = (await auth_client.get(REMINDERS)).json()

    await _put(auth_client, "America/Manaus")  # 18h30 lá
    after = (await auth_client.get(REMINDERS)).json()

    assert (before["time_zone"], before["next_reminder"]) == ("America/Sao_Paulo", "tomorrow")
    assert (after["time_zone"], after["next_reminder"]) == ("America/Manaus", "today")
    assert after["reminder_time"] == before["reminder_time"] == "19:00"
