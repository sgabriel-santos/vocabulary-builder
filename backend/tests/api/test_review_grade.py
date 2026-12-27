"""Nota e desfazer (RF-008, RF-009, RN-007, RN-011, RN-012, RN-019)."""

import uuid
from datetime import timedelta
from typing import Any

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Card, Occurrence, ReviewLog, Term, User
from app.domain.review import Phase
from app.domain.terms import TermStatus
from app.domain.time_zones import DEFAULT_TIME_ZONE, local_date
from tests.factories import make_card, make_enrichment, make_term
from tests.fakes.clock import FakeClock

SESSION = "/api/v1/review/session"
MIN = timedelta(minutes=1)
DAY = timedelta(days=1)


async def _card(db: AsyncSession, user: User, text: str = "give up", **card: Any) -> Card:
    term = await make_term(db, user, text)
    term.status = TermStatus.READY
    await make_enrichment(db, term)
    return await make_card(db, term, **card)


def _in_review(card_due: Any, interval: timedelta) -> dict[str, Any]:
    return {
        "phase": Phase.REVIEW,
        "step": None,
        "stability": float(interval.days),
        "difficulty": 5.0,
        "due_at": card_due,
        "last_review_at": card_due - interval,
        "reps": 4,
        "lapses": 1,
    }


async def _grade(
    client: AsyncClient, card: Card, rating: str = "good", **overrides: Any
) -> Response:
    body = {"rating": rating, "duration_ms": 5400, "version": card.version} | overrides
    return await client.post(f"/api/v1/cards/{card.id}/reviews", json=body)


async def _reload(db: AsyncSession, card_id: uuid.UUID) -> Card | None:
    return await db.scalar(
        select(Card).where(Card.id == card_id).execution_options(populate_existing=True)
    )


async def _logs(db: AsyncSession, card_id: uuid.UUID) -> list[ReviewLog]:
    return list(
        await db.scalars(
            select(ReviewLog)
            .where(ReviewLog.card_id == card_id)
            .order_by(ReviewLog.reviewed_at, ReviewLog.id)
            .execution_options(populate_existing=True)
        )
    )


async def test_requires_session(client: AsyncClient) -> None:
    response = await client.post(
        f"/api/v1/cards/{uuid.uuid4()}/reviews",
        json={"rating": "good", "duration_ms": 1, "version": 1},
    )

    assert response.status_code == 401


async def test_new_card_good_comes_back_in_ten_minutes(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    now = fake_clock.now()
    card = await _card(db_session, user, "give up", due_at=now, term_ready_at=now)
    other = await _card(db_session, user, "look after", due_at=now, term_ready_at=now - MIN)

    response = await _grade(auth_client, card)

    assert response.status_code == 200
    body = response.json()
    stored = await _reload(db_session, card.id)
    assert stored is not None
    assert (stored.due_at, stored.phase, stored.step) == (now + 10 * MIN, Phase.LEARNING, 1)
    assert (stored.reps, stored.lapses, stored.front_cursor, stored.version) == (1, 0, 1, 2)
    assert body["session"]["card"]["card_id"] == str(other.id)
    assert body["session"]["summary"]["done_new"] == 1

    fake_clock.advance(10 * MIN)
    shown = (await auth_client.get(SESSION)).json()["card"]

    assert (shown["card_id"], shown["version"]) == (str(card.id), 2)


async def test_review_again_counts_a_lapse(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    now = fake_clock.now()
    card = await _card(db_session, user, **_in_review(now - DAY, 4 * DAY))

    response = await _grade(auth_client, card, "again")

    assert response.status_code == 200
    stored = await _reload(db_session, card.id)
    assert stored is not None
    assert (stored.phase, stored.lapses, stored.reps) == (Phase.RELEARNING, 2, 5)
    assert stored.due_at == now + 10 * MIN
    assert stored.stability is not None and stored.stability < 4.0


async def test_log_records_the_grade(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    now = fake_clock.now()
    card = await _card(db_session, user, due_at=now)
    occurrence = Occurrence(
        term_id=card.term_id,
        original_text="gave up",
        context_sentence="She gave up.",
        captured_at=now,
    )
    db_session.add(occurrence)
    await db_session.flush()

    response = await _grade(auth_client, card, "hard", duration_ms=3210)

    (log,) = await _logs(db_session, card.id)
    assert response.json()["review_id"] == str(log.id)
    assert (log.user_id, log.rating, log.rating_source, log.exercise_type) == (
        user.id,
        "hard",
        "user",
        "recognition",
    )
    assert (log.front_kind, log.front_ref_id) == ("occurrence", occurrence.id)
    assert (log.duration_ms, log.was_new, log.reviewed_at, log.card_version_after) == (
        3210,
        True,
        now,
        2,
    )
    assert (log.state_before["reps"], log.state_before["stability"]) == (0, None)
    assert (log.state_after["reps"], log.state_after["front_cursor"]) == (1, 1)
    assert log.state_after["due_at"] == (now + timedelta(seconds=330)).isoformat()


async def test_front_of_only_the_term_logs_no_front(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    card = await _card(db_session, user)

    await _grade(auth_client, card)

    (log,) = await _logs(db_session, card.id)
    assert (log.front_kind, log.front_ref_id) == (None, None)


async def test_stale_version_is_refused(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    card = await _card(db_session, user, version=3)

    response = await _grade(auth_client, card, version=2)

    assert response.status_code == 409
    assert response.json() == {"detail": {"code": "card_stale"}}
    assert await _logs(db_session, card.id) == []


async def test_suspended_card_is_stale(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    card = await _card(db_session, user, suspended=True)

    response = await _grade(auth_client, card)

    assert response.status_code == 409
    assert response.json() == {"detail": {"code": "card_stale"}}


async def test_card_of_deleted_term_is_not_found(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    card = await _card(db_session, user)
    await auth_client.delete(f"/api/v1/terms/{card.term_id}")

    response = await _grade(auth_client, card)

    assert response.status_code == 404
    assert response.json() == {"detail": {"code": "card_not_found"}}


async def test_other_users_card_and_review_are_not_found(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, other_user: User
) -> None:
    theirs = await _card(db_session, other_user, "theirs")
    log = ReviewLog(
        user_id=other_user.id,
        card_id=theirs.id,
        rating="good",
        rating_source="user",
        exercise_type="recognition",
        duration_ms=1,
        was_new=True,
        reviewed_at=theirs.due_at,
        study_day=local_date(theirs.due_at, DEFAULT_TIME_ZONE),
        state_before={},
        state_after={},
        card_version_after=1,
    )
    db_session.add(log)
    await db_session.flush()

    grade = await _grade(auth_client, theirs)
    undo = await auth_client.post(f"/api/v1/reviews/{log.id}/undo", json={})

    assert (grade.status_code, grade.json()) == (404, {"detail": {"code": "card_not_found"}})
    assert (undo.status_code, undo.json()) == (404, {"detail": {"code": "review_not_found"}})


@pytest.mark.parametrize(
    "overrides", [{"duration_ms": -1}, {"rating": "perfect"}, {"version": 0}, {"rating": None}]
)
async def test_invalid_grade_is_rejected(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, overrides: dict[str, Any]
) -> None:
    card = await _card(db_session, user)

    response = await _grade(auth_client, card, **overrides)

    assert response.status_code == 422


async def test_grade_requires_origin(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    card = await _card(db_session, user)

    response = await auth_client.post(
        f"/api/v1/cards/{card.id}/reviews",
        json={"rating": "good", "duration_ms": 1, "version": 1},
        headers={"Origin": "http://evil.example"},
    )

    assert response.status_code == 403


# --- desfazer (RF-009) ---


async def test_undo_restores_the_card_and_shows_it_again(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    now = fake_clock.now()
    card = await _card(db_session, user, **_in_review(now - DAY, 4 * DAY))
    # Novo e mais prioritário depois da nota: o desfazer mostra o cartão restaurado mesmo assim.
    await _card(db_session, user, "look after", due_at=now, term_ready_at=now)
    before = (card.phase, card.step, card.stability, card.difficulty, card.due_at)
    before += (card.last_review_at, card.reps, card.lapses, card.front_cursor)
    graded = (await _grade(auth_client, card, "again")).json()

    response = await auth_client.post(f"/api/v1/reviews/{graded['review_id']}/undo", json={})

    assert response.status_code == 200
    body = response.json()
    stored = await _reload(db_session, card.id)
    assert stored is not None
    after = (stored.phase, stored.step, stored.stability, stored.difficulty, stored.due_at)
    after += (stored.last_review_at, stored.reps, stored.lapses, stored.front_cursor)
    assert after == before
    assert stored.version == 3
    assert await _logs(db_session, card.id) == []
    assert (body["card"]["card_id"], body["card"]["version"]) == (str(card.id), 3)
    assert body["summary"]["done_reviews"] == 0


async def test_undo_of_new_card_discounts_new_counter(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    card = await _card(db_session, user)
    graded = (await _grade(auth_client, card)).json()
    assert graded["session"]["summary"]["done_new"] == 1

    body = (await auth_client.post(f"/api/v1/reviews/{graded['review_id']}/undo", json={})).json()

    assert (body["summary"]["done_new"], body["summary"]["new"]) == (0, 1)
    stored = await _reload(db_session, card.id)
    assert stored is not None
    assert (stored.reps, stored.stability, stored.version) == (0, None, 3)


async def test_undo_of_a_grade_that_is_not_the_last_is_refused(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    card = await _card(db_session, user)
    first = (await _grade(auth_client, card)).json()
    fake_clock.advance(10 * MIN)
    await _grade(auth_client, card, version=2)

    response = await auth_client.post(f"/api/v1/reviews/{first['review_id']}/undo", json={})

    assert response.status_code == 409
    assert response.json() == {"detail": {"code": "undo_unavailable"}}
    assert len(await _logs(db_session, card.id)) == 2


async def test_undo_after_suspending_is_refused(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    card = await _card(db_session, user)
    graded = (await _grade(auth_client, card)).json()
    await auth_client.patch(f"/api/v1/cards/{card.id}", json={"suspended": True})

    response = await auth_client.post(f"/api/v1/reviews/{graded['review_id']}/undo", json={})

    assert response.status_code == 409
    assert response.json() == {"detail": {"code": "undo_unavailable"}}


async def test_unknown_review_is_not_found(auth_client: AsyncClient) -> None:
    response = await auth_client.post(f"/api/v1/reviews/{uuid.uuid4()}/undo", json={})

    assert response.status_code == 404
    assert response.json() == {"detail": {"code": "review_not_found"}}


async def test_undo_twice_is_refused(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    card = await _card(db_session, user)
    graded = (await _grade(auth_client, card)).json()
    undo = f"/api/v1/reviews/{graded['review_id']}/undo"
    await auth_client.post(undo, json={})

    response = await auth_client.post(undo, json={})

    assert response.status_code == 404
    count = await db_session.scalar(select(func.count()).select_from(ReviewLog))
    assert count == 0
    assert await db_session.get(Term, card.term_id) is not None
