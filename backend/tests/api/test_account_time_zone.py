"""Revisão, progresso e termos no dia da conta (F-26, RF-002, RN-003, RN-004)."""

from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import User
from tests.api.conftest import USER_PASSWORD
from tests.api.test_study_days import MIN, SESSION, _card, _days, _due, _grade, _undo
from tests.factories import make_study_day
from tests.fakes.clock import FakeClock

PROGRESS = "/api/v1/progress"
MANAUS, SAO_PAULO, SEOUL = "America/Manaus", "America/Sao_Paulo", "Asia/Seoul"
DAY_10, DAY_11 = date(2026, 12, 10), date(2026, 12, 11)
# 23:30 do dia 10 em Manaus; 00:30 do dia 11 em Brasília.
NOW = datetime(2026, 12, 11, 3, 30, tzinfo=UTC)


@pytest.fixture
def fake_clock() -> FakeClock:
    return FakeClock(NOW)


async def _move(db: AsyncSession, user: User, time_zone: str | None) -> None:
    user.time_zone = time_zone
    await db.flush()


async def _json(client: AsyncClient, url: str) -> dict[str, Any]:
    response = await client.get(url)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


async def _done_today(client: AsyncClient) -> int:
    done: int = (await _json(client, SESSION))["summary"]["done_reviews"]
    return done


async def test_grade_counts_on_the_local_day_until_local_midnight(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    await _move(db_session, user, MANAUS)
    card = await _card(db_session, user, "late", **_due(NOW))

    await _grade(auth_client, card.id, 1)

    assert await _days(db_session, user) == [(DAY_10, 1)]
    fake_clock.advance(29 * MIN)  # 23:59 em Manaus
    assert await _done_today(auth_client) == 1
    fake_clock.advance(2 * MIN)
    assert await _done_today(auth_client) == 0


async def test_account_without_zone_turns_the_day_in_brasilia(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    card = await _card(db_session, user, "late", **_due(NOW))

    await _grade(auth_client, card.id, 1)

    assert await _days(db_session, user) == [(DAY_11, 1)]
    assert await _done_today(auth_client) == 1
    fake_clock.advance(timedelta(days=1) - 29 * MIN)  # 00:01 do dia 12 em Brasília
    assert await _done_today(auth_client) == 0


@pytest.mark.parametrize(
    ("graded_in", "undone_in", "day"),
    [(SAO_PAULO, MANAUS, DAY_11), (MANAUS, SAO_PAULO, DAY_10)],
)
async def test_undo_after_switching_zones_releases_the_day_of_the_grade(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    graded_in: str,
    undone_in: str,
    day: date,
) -> None:
    await _move(db_session, user, graded_in)
    other_day = DAY_10 if day == DAY_11 else DAY_11
    await make_study_day(db_session, user, other_day)
    card = await _card(db_session, user, "a", **_due(NOW))
    graded = await _grade(auth_client, card.id, 1)
    assert sorted(await _days(db_session, user)) == [(DAY_10, 1), (DAY_11, 1)]

    await _move(db_session, user, undone_in)
    await _undo(auth_client, graded["review_id"])

    assert await _days(db_session, user) == [(other_day, 1)]


async def test_westward_switch_brings_back_the_counters_of_the_repeated_day(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    a, b, c = [await _card(db_session, user, text, **_due(NOW)) for text in ("a", "b", "c")]
    fake_clock.advance(-90 * MIN)  # 23:00 do dia 10 em Brasília
    await _grade(auth_client, a.id, 1)
    fake_clock.advance(70 * MIN)  # 00:10 do dia 11
    await _grade(auth_client, b.id, 1)
    await _grade(auth_client, c.id, 1)
    assert await _done_today(auth_client) == 2

    fake_clock.advance(20 * MIN)
    await _move(db_session, user, MANAUS)

    assert await _done_today(auth_client) == 1
    fake_clock.advance(31 * MIN)  # 00:01 do dia 11 em Manaus
    assert await _done_today(auth_client) == 2


async def test_progress_turns_at_local_midnight(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    await _move(db_session, user, MANAUS)
    await make_study_day(db_session, user, DAY_10)

    fake_clock.advance(29 * MIN)
    before = await _json(auth_client, PROGRESS)
    fake_clock.advance(2 * MIN)
    after = await _json(auth_client, PROGRESS)

    assert (before["today"], before["situation"]) == ("2026-12-10", "studied_today")
    assert (after["today"], after["situation"]) == ("2026-12-11", "pending_today")


@pytest.mark.parametrize(("time_zone", "due_in_days"), [(MANAUS, 0), (None, 1)])
async def test_due_in_days_in_list_detail_and_suspension(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    fake_clock: FakeClock,
    time_zone: str | None,
    due_in_days: int,
) -> None:
    await _move(db_session, user, time_zone)
    # Agora é meio-dia do dia 10; o vencimento cai entre as duas meias-noites.
    fake_clock.advance(datetime(2026, 12, 10, 16, tzinfo=UTC) - NOW)
    card = await _card(db_session, user, "a", **(_due(NOW) | {"due_at": NOW}))

    listed = (await _json(auth_client, "/api/v1/terms"))["items"][0]["review"]
    detail = (await _json(auth_client, f"/api/v1/terms/{card.term_id}"))["review"]
    suspended = await auth_client.patch(f"/api/v1/cards/{card.id}", json={"suspended": True})

    assert suspended.status_code == 200, suspended.text
    values = [listed["due_in_days"], detail["due_in_days"], suspended.json()["due_in_days"]]
    assert values == [due_in_days] * 3


async def test_two_accounts_have_their_own_days(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, other_user: User
) -> None:
    await _move(db_session, user, MANAUS)
    await _move(db_session, other_user, SEOUL)

    mine = await _json(auth_client, PROGRESS)
    login = await auth_client.post(
        "/api/v1/auth/login", json={"email": other_user.email, "password": USER_PASSWORD}
    )
    assert login.status_code == 204
    theirs = await _json(auth_client, PROGRESS)

    assert (mine["today"], theirs["today"]) == ("2026-12-10", "2026-12-11")
