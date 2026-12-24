"""Exercício na sessão de revisão (RF-001, RF-002, RN-001 a RN-004, D5)."""

from datetime import timedelta
from typing import Any

from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Occurrence, Term, User
from app.api.deps import exercise_config
from app.domain.exercises import ExerciseConfig, MaterialStatus
from app.domain.review import ExerciseType
from app.domain.terms import TermStatus
from tests.factories import (
    DEFAULT_CREATED_AT,
    AudioStatus,
    make_audio_clip,
    make_card,
    make_card_in_tier,
    make_enrichment,
    make_gap_sentence,
    make_review_log,
    make_term,
    make_term_distractors,
)

SESSION = "/api/v1/review/session"
GAP_TEXT = "Don't give up now."


async def _term(db: AsyncSession, user: User, text: str = "give up") -> Term:
    term = await make_term(db, user, text, occurrences=1, context_sentence="She gave up smoking.")
    term.status = TermStatus.READY
    await make_enrichment(db, term)
    return term


async def _exercise(client: AsyncClient) -> dict[str, Any]:
    response = await client.get(SESSION)
    assert response.status_code == 200
    card: dict[str, Any] = response.json()["card"]
    exercise: dict[str, Any] = card["exercise"]
    return exercise


async def _ready_clip(db: AsyncSession, user: User, text: str) -> None:
    await make_audio_clip(db, user, text, status=AudioStatus.READY)


async def test_new_card_with_distractors_is_multiple_choice(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _term(db_session, user)
    card = await make_card(db_session, term)
    await make_term_distractors(db_session, term)

    exercise = await _exercise(auth_client)

    assert exercise["type"] == "multiple_choice"
    assert sorted(exercise["options"]) == sorted(["desistir", "inveja", "vergonha", "raiva"])
    assert set(exercise) == {"type", "term", "front", "options"}
    assert exercise["term"]["text"] == "give up"
    assert exercise["front"]["text"] == "She gave up smoking."
    body = (await auth_client.get(SESSION)).json()
    assert "correct_index" not in str(body)
    assert body["card"]["card_id"] == str(card.id)


async def test_correct_option_is_the_highlighted_sense(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _term(db_session, user)
    occurrence = (
        await db_session.scalars(select(Occurrence).where(Occurrence.term_id == term.id))
    ).one()
    occurrence.sense_index = 1
    await make_card(db_session, term)
    await make_term_distractors(db_session, term)

    exercise = await _exercise(auth_client)

    assert "largar" in exercise["options"]
    assert "desistir" not in exercise["options"]


async def test_options_have_no_gender_marks(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _term(db_session, user)
    await make_card(db_session, term)
    await make_term_distractors(db_session, term, options=["cansado(a)", "bravo (a)", "triste"])

    exercise = await _exercise(auth_client)

    assert sorted(exercise["options"]) == ["bravo", "cansado", "desistir", "triste"]


async def test_options_keep_their_order_between_reads(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _term(db_session, user)
    await make_card(db_session, term)
    await make_term_distractors(db_session, term)

    first = await _exercise(auth_client)
    second = await _exercise(auth_client)

    assert first["options"] == second["options"]


async def test_without_distractors_it_is_recognition(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _term(db_session, user)
    await make_card(db_session, term)

    exercise = await _exercise(auth_client)

    assert exercise["type"] == "recognition"
    assert exercise["back"]["senses"][0]["translation_pt"] == "desistir"


async def test_distractors_of_an_old_revision_are_ignored(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _term(db_session, user)
    term.enrichment_revision = 2
    await make_card(db_session, term)
    await make_term_distractors(db_session, term, enrichment_revision=1)

    assert (await _exercise(auth_client))["type"] == "recognition"


async def test_failed_distractors_are_ignored(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _term(db_session, user)
    await make_card(db_session, term)
    await make_term_distractors(db_session, term, status=MaterialStatus.FAILED)

    assert (await _exercise(auth_client))["type"] == "recognition"


async def test_distractor_equal_to_the_translation_falls_back(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _term(db_session, user)
    await make_card(db_session, term)
    await make_term_distractors(db_session, term, options=["Desistir", "vergonha", "raiva"])

    assert (await _exercise(auth_client))["type"] == "recognition"


async def test_tier_two_listens_first_with_only_the_audio(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _term(db_session, user)
    await make_card_in_tier(db_session, term, 2)
    await _ready_clip(db_session, user, "She gave up smoking.")

    exercise = await _exercise(auth_client)

    assert exercise["type"] == "listening"
    assert set(exercise) == {"type", "front_audio"}
    assert exercise["front_audio"]["status"] == "ready"


async def test_tier_two_after_a_listening_log_is_recognition(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _term(db_session, user)
    card = await make_card_in_tier(db_session, term, 2)
    await _ready_clip(db_session, user, "She gave up smoking.")
    await make_review_log(
        db_session,
        card,
        DEFAULT_CREATED_AT - timedelta(days=8),
        exercise_type=ExerciseType.LISTENING.value,
    )

    assert (await _exercise(auth_client))["type"] == "recognition"


async def test_tier_two_without_front_audio_is_recognition(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _term(db_session, user)
    await make_card_in_tier(db_session, term, 2)

    assert (await _exercise(auth_client))["type"] == "recognition"


async def test_tier_three_gap_has_segments_and_no_answer(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _term(db_session, user)
    card = await make_card_in_tier(db_session, term, 3)
    gap = await make_gap_sentence(db_session, card, text=GAP_TEXT, parts=[[6, 13]])
    await _ready_clip(db_session, user, GAP_TEXT)

    exercise = await _exercise(auth_client)

    assert exercise == {
        "type": "gap",
        "gap_sentence_id": str(gap.id),
        "segments": [
            {"text": "Don't ", "blank": None},
            {"text": None, "blank": 0},
            {"text": " now.", "blank": None},
        ],
        "blank_count": 1,
        "translation_pt": "Não desista agora.",
        "translation_highlight": [4, 11],
    }


async def test_gap_without_audio_is_recognition(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _term(db_session, user)
    card = await make_card_in_tier(db_session, term, 3)
    await make_gap_sentence(db_session, card)

    assert (await _exercise(auth_client))["type"] == "recognition"


async def test_the_oldest_unused_gap_with_audio_is_presented(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _term(db_session, user)
    card = await make_card_in_tier(db_session, term, 3)
    await make_gap_sentence(
        db_session, card, text="Never give up.", parts=[[6, 13]], used_at=DEFAULT_CREATED_AT
    )
    older = await make_gap_sentence(db_session, card, text="Do not give up.", parts=[[7, 14]])
    await make_gap_sentence(db_session, card, text=GAP_TEXT, parts=[[6, 13]])
    await _ready_clip(db_session, user, "Do not give up.")
    await _ready_clip(db_session, user, GAP_TEXT)

    assert (await _exercise(auth_client))["gap_sentence_id"] == str(older.id)


async def test_gap_without_audio_tries_the_next_sentence(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _term(db_session, user)
    card = await make_card_in_tier(db_session, term, 3)
    await make_gap_sentence(db_session, card, text="Do not give up.", parts=[[7, 14]])
    second = await make_gap_sentence(db_session, card, text=GAP_TEXT, parts=[[6, 13]])
    await _ready_clip(db_session, user, GAP_TEXT)

    assert (await _exercise(auth_client))["gap_sentence_id"] == str(second.id)


async def test_changing_the_threshold_changes_the_exercise(
    app: FastAPI, auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _term(db_session, user)
    await make_card_in_tier(db_session, term, 2)
    await _ready_clip(db_session, user, "She gave up smoking.")
    assert (await _exercise(auth_client))["type"] == "listening"

    app.dependency_overrides[exercise_config] = lambda: ExerciseConfig(tier2_days=30, tier3_days=60)
    await make_term_distractors(db_session, term)

    assert (await _exercise(auth_client))["type"] == "multiple_choice"


async def test_upcoming_audio_of_a_gap_card_is_empty(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    first_term = await _term(db_session, user, "give up")
    await make_card_in_tier(
        db_session, first_term, 1, due_at=DEFAULT_CREATED_AT - timedelta(days=1)
    )
    await _ready_clip(db_session, user, "give up")
    gap_term = await _term(db_session, user, "give in")
    card = await make_card_in_tier(db_session, gap_term, 3)
    await make_gap_sentence(db_session, card, text=GAP_TEXT, parts=[[6, 13]])
    await _ready_clip(db_session, user, GAP_TEXT)
    await _ready_clip(db_session, user, "give in")

    body = (await auth_client.get(SESSION)).json()

    # O cartão vencido há mais tempo vem antes: a lacuna é a seguinte e não adianta áudio.
    assert body["card"]["exercise"]["type"] != "gap"
    assert body["card"]["exercise"]["term"]["text"] == "give up"
    assert body["upcoming_audio"] == []
