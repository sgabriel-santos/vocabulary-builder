"""Nota e desfazer com o exercício (RF-013, RF-014, RN-002, RN-010, D6, D13)."""

from datetime import UTC, datetime
from typing import Any

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Card, GapSentence, ReviewLog, Term, User
from app.domain.exercises import ExerciseConfig, MaterialStatus
from app.domain.terms import TermStatus
from tests.factories import (
    AudioStatus,
    make_audio_clip,
    make_card,
    make_card_in_tier,
    make_enrichment,
    make_gap_sentence,
    make_term,
    make_term_distractors,
)

SESSION = "/api/v1/review/session"
GAP_TEXT = "Don't give up now."
FRONT = "She gave up smoking."


async def _term(db: AsyncSession, user: User) -> Term:
    term = await make_term(db, user, "give up", occurrences=1, context_sentence=FRONT)
    term.status = TermStatus.READY
    await make_enrichment(db, term)
    return term


async def _gap_card(db: AsyncSession, user: User) -> tuple[Card, GapSentence]:
    card = await make_card_in_tier(db, await _term(db, user), 3)
    gap = await make_gap_sentence(db, card, text=GAP_TEXT, parts=[[6, 13]])
    await make_audio_clip(db, user, GAP_TEXT, status=AudioStatus.READY)
    return card, gap


async def _grade(client: AsyncClient, card: Card, exercise: dict[str, Any] | None) -> Response:
    body: dict[str, Any] = {"rating": "good", "duration_ms": 3000, "version": card.version}
    if exercise is not None:
        body["exercise"] = exercise
    return await client.post(f"/api/v1/cards/{card.id}/reviews", json=body)


async def _log(db: AsyncSession, card: Card) -> ReviewLog:
    query = select(ReviewLog).where(ReviewLog.card_id == card.id)
    return (await db.scalars(query.execution_options(populate_existing=True))).one()


async def _make_due(db: AsyncSession, card: Card, stability: float | None = None) -> None:
    await db.refresh(card)
    if stability is not None:
        card.stability = stability
    card.due_at = datetime(2000, 1, 1, tzinfo=UTC)
    await db.flush()


async def _gap(db: AsyncSession, gap: GapSentence) -> GapSentence:
    await db.refresh(gap)
    return gap


async def test_grade_without_exercise_logs_recognition(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    card = await make_card(db_session, await _term(db_session, user))

    await _grade(auth_client, card, None)

    log = await _log(db_session, card)
    assert (log.exercise_type, log.switched, log.suggested_rating, log.answer) == (
        "recognition",
        False,
        None,
        None,
    )


async def test_answered_multiple_choice_is_logged_with_answer_and_suggestion(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _term(db_session, user)
    card = await make_card(db_session, term)
    await make_term_distractors(db_session, term)
    options = (await auth_client.get(SESSION)).json()["card"]["exercise"]["options"]
    index = options.index("desistir")

    await _grade(
        auth_client,
        card,
        {"presented": "multiple_choice", "switched": False, "choice_index": index},
    )

    log = await _log(db_session, card)
    assert log.exercise_type == "multiple_choice"
    assert log.suggested_rating == "good"
    assert log.answer == {"choice_index": index, "choice_text": "desistir"}
    assert log.front_kind is not None


async def test_user_rating_wins_over_the_suggestion(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _term(db_session, user)
    card = await make_card(db_session, term)
    await make_term_distractors(db_session, term)
    options = (await auth_client.get(SESSION)).json()["card"]["exercise"]["options"]
    wrong = (options.index("desistir") + 1) % 4

    await _grade(
        auth_client,
        card,
        {"presented": "multiple_choice", "switched": False, "choice_index": wrong},
    )

    log = await _log(db_session, card)
    assert (log.rating, log.suggested_rating) == ("good", "again")


async def test_switched_multiple_choice_is_logged_as_recognition(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _term(db_session, user)
    card = await make_card(db_session, term)
    await make_term_distractors(db_session, term)

    await _grade(auth_client, card, {"presented": "multiple_choice", "switched": True})

    log = await _log(db_session, card)
    assert (log.exercise_type, log.switched, log.suggested_rating) == ("recognition", True, None)


async def test_listening_is_logged_and_switched_listening_is_recognition(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _term(db_session, user)
    card = await make_card_in_tier(db_session, term, 2)
    await make_audio_clip(db_session, user, FRONT, status=AudioStatus.READY)

    await _grade(auth_client, card, {"presented": "listening", "switched": False})
    first = await _log(db_session, card)
    undo = await auth_client.post(f"/api/v1/reviews/{first.id}/undo", json={})
    assert undo.json()["card"]["exercise"]["type"] == "listening"
    await db_session.refresh(card)
    await _grade(auth_client, card, {"presented": "listening", "switched": True})

    log = await _log(db_session, card)
    assert (log.exercise_type, log.switched) == ("recognition", True)
    await _make_due(db_session, card, stability=float(ExerciseConfig().tier2_days))
    exercise = (await auth_client.get(SESSION)).json()["card"]["exercise"]
    assert exercise["type"] == "listening"


async def test_answered_gap_is_logged_and_marks_the_sentence_used(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    card, gap = await _gap_card(db_session, user)

    await _grade(
        auth_client,
        card,
        {
            "presented": "gap",
            "switched": False,
            "gap_sentence_id": str(gap.id),
            "parts": ["give up"],
            "hint_used": True,
        },
    )

    log = await _log(db_session, card)
    assert log.exercise_type == "gap"
    assert log.answer == {"parts": ["give up"]}
    assert log.hint_used is True
    assert log.suggested_rating == "hard"
    assert log.gap_sentence_id == gap.id
    assert (log.front_kind, log.front_ref_id) == (None, None)
    assert (await _gap(db_session, gap)).used_at is not None


async def test_switched_gap_keeps_the_sentence_unused_and_presents_it_again(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    card, gap = await _gap_card(db_session, user)

    await _grade(
        auth_client,
        card,
        {"presented": "gap", "switched": True, "gap_sentence_id": str(gap.id)},
    )

    log = await _log(db_session, card)
    assert (log.exercise_type, log.switched, log.gap_sentence_id) == ("recognition", True, gap.id)
    assert (await _gap(db_session, gap)).used_at is None
    assert log.front_kind is not None
    await _make_due(db_session, card, stability=float(ExerciseConfig().tier3_days))
    exercise = (await auth_client.get(SESSION)).json()["card"]["exercise"]
    assert (exercise["type"], exercise["gap_sentence_id"]) == ("gap", str(gap.id))


async def test_undo_gap_frees_the_sentence_even_with_a_newer_ready_one(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    card, gap = await _gap_card(db_session, user)
    await _grade(
        auth_client,
        card,
        {"presented": "gap", "switched": False, "gap_sentence_id": str(gap.id), "parts": ["quit"]},
    )
    newer = await make_gap_sentence(db_session, card, text="Never give up.", parts=[[6, 13]])
    await make_audio_clip(db_session, user, "Never give up.", status=AudioStatus.READY)
    log = await _log(db_session, card)

    response = await auth_client.post(f"/api/v1/reviews/{log.id}/undo", json={})

    exercise = response.json()["card"]["exercise"]
    assert exercise["type"] == "gap"
    assert exercise["gap_sentence_id"] == str(gap.id)
    assert (await _gap(db_session, gap)).used_at is None
    assert (await _gap(db_session, newer)).used_at is None


async def test_undo_keeps_a_sentence_used_by_an_earlier_review(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    card, gap = await _gap_card(db_session, user)
    earlier = datetime(2026, 1, 1, tzinfo=UTC)
    gap.used_at = earlier
    await db_session.flush()
    await _grade(
        auth_client,
        card,
        {"presented": "gap", "gap_sentence_id": str(gap.id), "parts": ["give up"]},
    )
    log = await _log(db_session, card)

    await auth_client.post(f"/api/v1/reviews/{log.id}/undo", json={})

    assert (await _gap(db_session, gap)).used_at == earlier


@pytest.mark.parametrize(
    "exercise",
    [
        {"presented": "recognition", "switched": True},
        {"presented": "listening", "choice_index": 0},
        {"presented": "multiple_choice", "choice_index": 0, "hint_used": True},
        {"presented": "multiple_choice", "parts": ["x"]},
    ],
)
async def test_exercise_fields_that_do_not_match_presented_are_422(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, exercise: dict[str, Any]
) -> None:
    card = await make_card(db_session, await _term(db_session, user))

    response = await _grade(auth_client, card, exercise)

    assert response.status_code == 422


async def test_undo_multiple_choice_restores_the_same_options(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _term(db_session, user)
    card = await make_card(db_session, term)
    await make_term_distractors(db_session, term)
    before = (await auth_client.get(SESSION)).json()["card"]["exercise"]["options"]
    await _grade(auth_client, card, {"presented": "multiple_choice", "choice_index": 0})
    log = await _log(db_session, card)

    response = await auth_client.post(f"/api/v1/reviews/{log.id}/undo", json={})

    assert response.json()["card"]["exercise"]["options"] == before


async def test_grade_after_distractors_were_removed_logs_without_suggestion(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _term(db_session, user)
    card = await make_card(db_session, term)
    row = await make_term_distractors(db_session, term)
    row.status = MaterialStatus.FAILED.value
    await db_session.flush()

    response = await _grade(auth_client, card, {"presented": "multiple_choice", "choice_index": 1})

    assert response.status_code == 200
    log = await _log(db_session, card)
    assert (log.exercise_type, log.suggested_rating, log.answer) == ("multiple_choice", None, None)


async def test_grade_after_gap_sentence_was_deleted_or_is_not_ready_logs_without_suggestion(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    card, gap = await _gap_card(db_session, user)
    deleted = {"presented": "gap", "gap_sentence_id": str(gap.id), "parts": ["give up"]}
    gap.status = MaterialStatus.FAILED.value
    await db_session.flush()

    not_ready = await _grade(auth_client, card, deleted)

    assert not_ready.status_code == 200
    log = await _log(db_session, card)
    assert (log.exercise_type, log.suggested_rating, log.gap_sentence_id) == ("gap", None, None)
    await auth_client.post(f"/api/v1/reviews/{log.id}/undo", json={})
    await db_session.refresh(card)
    await db_session.delete(gap)
    await db_session.flush()

    gone = await _grade(auth_client, card, deleted)

    assert gone.status_code == 200
    log = await _log(db_session, card)
    assert (log.suggested_rating, log.gap_sentence_id) == (None, None)
