import uuid
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import GapSentence, ProviderCallLog, Term, TermDistractors, User
from app.domain.enrichment import ProviderOperation
from app.domain.exercises import MaterialStatus
from app.domain.review import ExerciseType
from tests.factories import (
    make_card_in_tier,
    make_gap_sentence,
    make_review_log,
    make_term,
    make_term_distractors,
)


async def _term(db: AsyncSession) -> Term:
    user = User(email="material@example.com", password_hash="x")
    db.add(user)
    await db.flush()
    return await make_term(db, user, "give up")


async def _count(db: AsyncSession, model: Any) -> int:
    return await db.scalar(select(func.count()).select_from(model)) or 0


async def test_new_term_starts_at_revision_zero(db_session: AsyncSession) -> None:
    assert (await _term(db_session)).enrichment_revision == 0


async def test_deleting_term_cascades_distractors_and_gap_sentences(
    db_session: AsyncSession,
) -> None:
    term = await _term(db_session)
    card = await make_card_in_tier(db_session, term, 3)
    await make_term_distractors(db_session, term)
    await make_gap_sentence(db_session, card)

    await db_session.delete(term)
    await db_session.flush()

    assert await _count(db_session, TermDistractors) == 0
    assert await _count(db_session, GapSentence) == 0


async def test_one_distractor_set_per_term(db_session: AsyncSession) -> None:
    term = await _term(db_session)
    await make_term_distractors(db_session, term)

    with pytest.raises(IntegrityError, match="uq_term_distractors_term_id"):
        await make_term_distractors(db_session, term)


async def test_deleting_gap_sentence_nulls_the_log_reference(db_session: AsyncSession) -> None:
    term = await _term(db_session)
    card = await make_card_in_tier(db_session, term, 3)
    sentence = await make_gap_sentence(db_session, card)
    log = await make_review_log(
        db_session,
        card,
        sentence.created_at,
        exercise_type=ExerciseType.GAP.value,
        gap_sentence_id=sentence.id,
        suggested_rating="good",
        answer={"parts": ["give up"]},
        hint_used=False,
    )

    await db_session.delete(sentence)
    await db_session.flush()
    await db_session.refresh(log)

    assert log.gap_sentence_id is None
    assert (log.switched, log.hint_used, log.answer) == (False, False, {"parts": ["give up"]})


@pytest.mark.parametrize("model", ["distractors", "gap"])
async def test_material_status_check(db_session: AsyncSession, model: str) -> None:
    term = await _term(db_session)
    card = await make_card_in_tier(db_session, term, 3)
    row = (
        await make_term_distractors(db_session, term, status=MaterialStatus.PENDING)
        if model == "distractors"
        else await make_gap_sentence(db_session, card, status=MaterialStatus.PENDING)
    )

    row.status = "bogus"
    with pytest.raises(IntegrityError, match=r"ck_\w+_status"):
        await db_session.flush()


@pytest.mark.parametrize(
    ("column", "value"),
    [("exercise_type", "bogus"), ("suggested_rating", "bogus")],
)
async def test_review_log_new_check_constraints(
    db_session: AsyncSession, column: str, value: str
) -> None:
    term = await _term(db_session)
    card = await make_card_in_tier(db_session, term, 1)

    with pytest.raises(IntegrityError, match=f"ck_review_logs_{column}"):
        await make_review_log(db_session, card, card.due_at, **{column: value})


async def _log_call(db: AsyncSession, term: Term, operation: str) -> None:
    db.add(
        ProviderCallLog(
            user_id=term.user_id,
            term_id=term.id,
            processing_id=uuid.uuid4(),
            provider="fake",
            model="fake-model",
            operation=operation,
            latency_ms=10,
            estimated_cost_usd=Decimal("0.001"),
            success=True,
        )
    )
    await db.flush()


@pytest.mark.parametrize(
    "operation", [o.value for o in ProviderOperation if "distractors" in o or "gap" in o]
)
async def test_call_log_accepts_the_new_operations(
    db_session: AsyncSession, operation: str
) -> None:
    await _log_call(db_session, await _term(db_session), operation)


async def test_call_log_rejects_unknown_operation(db_session: AsyncSession) -> None:
    with pytest.raises(IntegrityError, match="ck_provider_call_logs_operation"):
        await _log_call(db_session, await _term(db_session), "bogus")
