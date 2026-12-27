"""Dia estudado gravado e desfeito (RN-001, RN-004) e marcação do extra (RN-005)."""

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

from httpx import AsyncClient
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Card, ReviewLog, StudyDay, User, UserLanguage
from app.domain.review import Phase
from app.domain.terms import TermStatus
from app.domain.time_zones import DEFAULT_TIME_ZONE, local_date
from tests.factories import make_card, make_enrichment, make_term
from tests.fakes.clock import FakeClock

SESSION = "/api/v1/review/session"
MIN = timedelta(minutes=1)


async def _card(db: AsyncSession, user: User, text: str, **card: Any) -> Card:
    term = await make_term(db, user, text)
    term.status = TermStatus.READY
    await make_enrichment(db, term)
    return await make_card(db, term, **card)


def _due(now: datetime, days_ago: int = 10) -> dict[str, Any]:
    return {
        "phase": Phase.REVIEW,
        "step": None,
        "stability": 10.0,
        "difficulty": 5.0,
        "reps": 3,
        "due_at": now - timedelta(days=1),
        "last_review_at": now - timedelta(days=days_ago),
    }


async def _grade(
    client: AsyncClient,
    card_id: uuid.UUID | str,
    version: int,
    rating: str = "good",
    *,
    extend: bool = False,
) -> dict[str, Any]:
    response = await client.post(
        f"/api/v1/cards/{card_id}/reviews",
        json={"rating": rating, "duration_ms": 1000, "version": version, "extend": extend},
    )
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


async def _undo(client: AsyncClient, review_id: str) -> None:
    response = await client.post(f"/api/v1/reviews/{review_id}/undo", json={})
    assert response.status_code == 200, response.text


async def _days(db: AsyncSession, user: User) -> list[tuple[date, int]]:
    rows = await db.execute(
        select(StudyDay.day, StudyDay.activity_count)
        .where(StudyDay.user_id == user.id)
        .order_by(StudyDay.day)
    )
    return [(day, count) for day, count in rows]


async def _marks(db: AsyncSession, card: Card) -> list[bool]:
    return list(
        await db.scalars(
            select(ReviewLog.beyond_goal)
            .where(ReviewLog.card_id == card.id)
            .order_by(ReviewLog.reviewed_at, ReviewLog.id)
        )
    )


async def test_grades_add_up_on_the_same_day_and_undo_releases_it(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    now = fake_clock.now()
    a = await _card(db_session, user, "a", **_due(now))
    b = await _card(db_session, user, "b", **_due(now))
    today = local_date(now, DEFAULT_TIME_ZONE)

    first = await _grade(auth_client, a.id, 1)
    assert await _days(db_session, user) == [(today, 1)]
    second = await _grade(auth_client, b.id, 1)
    assert await _days(db_session, user) == [(today, 2)]

    await _undo(auth_client, second["review_id"])
    assert await _days(db_session, user) == [(today, 1)]
    await _undo(auth_client, first["review_id"])
    assert await _days(db_session, user) == []


async def test_deleting_a_term_keeps_the_day_after_undoing_another_grade(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    now = fake_clock.now()
    a = await _card(db_session, user, "a", **_due(now))
    b = await _card(db_session, user, "b", **_due(now))
    await _grade(auth_client, a.id, 1)
    graded_b = await _grade(auth_client, b.id, 1)

    assert (await auth_client.delete(f"/api/v1/terms/{a.term_id}")).status_code == 204
    assert await _days(db_session, user) == [(local_date(now, DEFAULT_TIME_ZONE), 2)]
    await _undo(auth_client, graded_b["review_id"])

    assert await _days(db_session, user) == [(local_date(now, DEFAULT_TIME_ZONE), 1)]


async def test_undo_after_midnight_releases_the_day_of_the_grade(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    # 23:59 em Brasília.
    start = fake_clock.now()
    late = datetime(start.year, start.month, start.day, 2, 59, tzinfo=UTC) + timedelta(days=1)
    fake_clock.advance(late - start)
    a = await _card(db_session, user, "a", **_due(late))
    graded = await _grade(auth_client, a.id, 1)
    assert await _days(db_session, user) == [(local_date(late, DEFAULT_TIME_ZONE), 1)]

    fake_clock.advance(2 * MIN)
    assert local_date(fake_clock.now(), DEFAULT_TIME_ZONE) != local_date(late, DEFAULT_TIME_ZONE)
    await _undo(auth_client, graded["review_id"])

    assert await _days(db_session, user) == []


async def test_capturing_importing_and_drawing_do_not_mark_the_day(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    created = await auth_client.post("/api/v1/terms", json={"term": "grumpy"})
    imported = await auth_client.post("/api/v1/terms/bulk", json={"text": "give up\nset off"})
    drawn = await auth_client.post("/api/v1/practice/draws", json={"count": 2})

    assert (created.status_code, imported.status_code, drawn.status_code) == (201, 200, 200), (
        created.text,
        imported.text,
        drawn.text,
    )
    assert await _days(db_session, user) == []


async def test_only_cards_outside_the_normal_queue_are_beyond_the_goal(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    await db_session.execute(
        update(UserLanguage).where(UserLanguage.user_id == user.id).values(reviews_per_day=10)
    )
    now = fake_clock.now()
    cards = [await _card(db_session, user, f"due {i}", **_due(now, 20 - i)) for i in range(11)]
    by_id = {str(c.id): c for c in cards}

    # `extend` num cartão que está na fila do modo normal não o marca.
    served = (await auth_client.get(SESSION)).json()["card"]
    in_queue = by_id[served["card_id"]]
    await _grade(auth_client, in_queue.id, served["version"], "again", extend=True)
    for _ in range(9):
        served = (await auth_client.get(SESSION)).json()["card"]
        await _grade(auth_client, served["card_id"], served["version"])
    fake_clock.advance(10 * MIN)
    served = (await auth_client.get(SESSION)).json()["card"]
    assert served["card_id"] == str(in_queue.id)
    await _grade(auth_client, in_queue.id, served["version"])

    served = (await auth_client.get(SESSION, params={"extend": True})).json()["card"]
    extra = by_id[served["card_id"]]
    await _grade(auth_client, extra.id, served["version"], "again", extend=True)
    fake_clock.advance(10 * MIN)
    served = (await auth_client.get(SESSION, params={"extend": True})).json()["card"]
    assert served["card_id"] == str(extra.id)
    await _grade(auth_client, extra.id, served["version"], extend=True)

    assert await _marks(db_session, in_queue) == [False, False]
    # O retorno de um extra já está na fila normal; ele segue extra pelo primeiro log (bool_or).
    assert await _marks(db_session, extra) == [True, False]
