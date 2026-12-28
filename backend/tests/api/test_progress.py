"""`GET /progress` e `GET /progress/calendar` (RF-008, RF-009, RN-003)."""

from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import User
from app.domain.languages import Language
from tests.factories import make_study_day, make_user_language
from tests.fakes.clock import FakeClock

PROGRESS = "/api/v1/progress"
CALENDAR = "/api/v1/progress/calendar"
# Terça-feira, meio-dia em Brasília.
NOW = datetime(2026, 12, 22, 15, tzinfo=UTC)
TODAY = date(2026, 12, 22)


@pytest.fixture
def fake_clock() -> FakeClock:
    # O login acontece neste instante: avançar meses depois dele expiraria a sessão.
    return FakeClock(NOW)


def _ago(days: int) -> date:
    return TODAY - timedelta(days=days)


async def _progress(client: AsyncClient) -> dict[str, Any]:
    response = await client.get(PROGRESS)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


@pytest.mark.parametrize(
    ("days_ago", "situation", "current", "best"),
    [
        ([], "never", 0, 0),
        ([3, 4], "broken", 0, 2),
        ([1, 2], "pending_today", 2, 2),
        ([0, 1], "studied_today", 2, 2),
        ([0, 1, 2, 5, 6], "new_record", 3, 3),
    ],
)
async def test_progress_situations(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    days_ago: list[int],
    situation: str,
    current: int,
    best: int,
) -> None:
    for n in days_ago:
        await make_study_day(db_session, user, _ago(n))

    body = await _progress(auth_client)

    assert (body["situation"], body["current_streak"], body["best_streak"]) == (
        situation,
        current,
        best,
    )
    assert body["total_days"] == len(days_ago)
    assert body["first_day"] == (str(_ago(max(days_ago))) if days_ago else None)


async def test_progress_week_runs_from_monday_to_sunday(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    await make_study_day(db_session, user, date(2026, 12, 21))

    body = await _progress(auth_client)

    assert body["today"] == "2026-12-22"
    assert body["week"] == [
        {"date": f"2026-12-{day}", "studied": day == 21} for day in range(21, 28)
    ]


@pytest.mark.parametrize(
    ("now", "today", "situation"),
    [
        # 23:59 e 00:01 de Brasília (UTC-3).
        (datetime(2026, 12, 23, 2, 59, tzinfo=UTC), "2026-12-22", "studied_today"),
        (datetime(2026, 12, 23, 3, 1, tzinfo=UTC), "2026-12-23", "pending_today"),
    ],
)
async def test_progress_today_is_the_brasilia_day(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    fake_clock: FakeClock,
    now: datetime,
    today: str,
    situation: str,
) -> None:
    fake_clock.advance(now - fake_clock.now())
    await make_study_day(db_session, user, TODAY)

    body = await _progress(auth_client)

    assert (body["today"], body["situation"]) == (today, situation)


@pytest.mark.parametrize(
    ("saved", "expected"), [(None, "America/Sao_Paulo"), ("America/Manaus", "America/Manaus")]
)
async def test_progress_tells_the_account_time_zone(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    saved: str | None,
    expected: str,
) -> None:
    user.time_zone = saved
    await db_session.flush()

    body = await _progress(auth_client)

    assert body["time_zone"] == expected


async def test_progress_and_calendar_do_not_change_with_the_language(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    await make_study_day(db_session, user, TODAY)
    await make_user_language(db_session, user, Language.KO, active=False)
    before = await _progress(auth_client)
    calendar = (await auth_client.get(CALENDAR, params={"month": "2026-12"})).json()

    switched = await auth_client.put("/api/v1/languages/active", json={"language": "ko"})

    assert switched.status_code == 200, switched.text
    assert await _progress(auth_client) == before
    assert (await auth_client.get(CALENDAR, params={"month": "2026-12"})).json() == calendar


async def test_calendar_lists_only_the_month_in_order(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    for day in (date(2026, 12, 31), date(2026, 11, 30), date(2027, 1, 1), date(2026, 12, 1)):
        await make_study_day(db_session, user, day)

    response = await auth_client.get(CALENDAR, params={"month": "2026-12"})

    assert response.status_code == 200, response.text
    assert response.json() == {"month": "2026-12", "days": ["2026-12-01", "2026-12-31"]}


@pytest.mark.parametrize("month", ["2026-10", "2099-12"])
async def test_calendar_month_without_study_is_empty(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, month: str
) -> None:
    await make_study_day(db_session, user, TODAY)

    response = await auth_client.get(CALENDAR, params={"month": month})

    assert response.json() == {"month": month, "days": []}


@pytest.mark.parametrize(
    "month", [None, "", "2026-13", "2026-00", "2026-1", "1999-12", "2026-12-01"]
)
async def test_calendar_rejects_invalid_month(auth_client: AsyncClient, month: str | None) -> None:
    params = {} if month is None else {"month": month}

    response = await auth_client.get(CALENDAR, params=params)

    assert response.status_code == 422


@pytest.mark.parametrize("path", [PROGRESS, f"{CALENDAR}?month=2026-12"])
async def test_progress_requires_session(client: AsyncClient, path: str) -> None:
    response = await client.get(path)

    assert response.status_code == 401
