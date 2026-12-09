import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy import delete, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import (
    PracticeAttempt,
    PracticeRound,
    PracticeRoundTerm,
    ProviderCallLog,
    Term,
    User,
)
from app.domain.enrichment import ProviderOperation
from tests.factories import make_practice_attempt, make_practice_round, make_term

NOW = datetime(2026, 12, 9, 15, tzinfo=UTC)


async def _user(db: AsyncSession, email: str = "practice@example.com") -> User:
    user = User(email=email, password_hash="x")
    db.add(user)
    await db.flush()
    return user


async def _count(db: AsyncSession, model: type) -> int:
    return await db.scalar(select(func.count()).select_from(model)) or 0


async def test_deleting_user_cascades_rounds_terms_and_attempts(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    practice_round = await make_practice_round(
        db_session, user, [await make_term(db_session, user, "give up")]
    )
    await make_practice_attempt(db_session, practice_round)

    await db_session.execute(delete(User).where(User.id == user.id))

    for model in (PracticeRound, PracticeRoundTerm, PracticeAttempt):
        assert await _count(db_session, model) == 0


async def test_deleting_term_keeps_round_with_text_and_null_reference(
    db_session: AsyncSession,
) -> None:
    user = await _user(db_session)
    term = await make_term(db_session, user, "give up")
    practice_round = await make_practice_round(db_session, user, [term])

    await db_session.execute(delete(Term).where(Term.id == term.id))

    round_term = await db_session.scalar(
        select(PracticeRoundTerm)
        .where(PracticeRoundTerm.round_id == practice_round.id)
        .execution_options(populate_existing=True)
    )
    assert round_term is not None
    assert (round_term.term_id, round_term.term_text) == (None, "give up")


async def test_deleting_round_cascades_terms_and_attempts(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    practice_round = await make_practice_round(
        db_session, user, [await make_term(db_session, user, "give up")]
    )
    await make_practice_attempt(db_session, practice_round)

    await db_session.execute(delete(PracticeRound).where(PracticeRound.id == practice_round.id))

    assert await _count(db_session, PracticeRoundTerm) == 0
    assert await _count(db_session, PracticeAttempt) == 0


@pytest.mark.parametrize("position", [0, 5])
async def test_position_range(db_session: AsyncSession, position: int) -> None:
    practice_round = await make_practice_round(db_session, await _user(db_session), [])
    db_session.add(PracticeRoundTerm(round_id=practice_round.id, position=position, term_text="x"))

    with pytest.raises(IntegrityError, match="ck_practice_round_terms_position_range"):
        await db_session.flush()


async def test_same_term_twice_in_a_round_is_refused(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    term = await make_term(db_session, user, "give up")
    practice_round = await make_practice_round(db_session, user, [term])
    db_session.add(
        PracticeRoundTerm(round_id=practice_round.id, position=2, term_id=term.id, term_text="x")
    )

    with pytest.raises(IntegrityError, match="uq_practice_round_terms_round_id_term_id"):
        await db_session.flush()


async def test_two_deleted_terms_can_share_a_round(db_session: AsyncSession) -> None:
    practice_round = await make_practice_round(db_session, await _user(db_session), [])
    db_session.add_all(
        PracticeRoundTerm(round_id=practice_round.id, position=p, term_text=f"t{p}") for p in (1, 2)
    )
    await db_session.flush()

    assert await _count(db_session, PracticeRoundTerm) == 2


async def test_naturalness_is_restricted(db_session: AsyncSession) -> None:
    practice_round = await make_practice_round(db_session, await _user(db_session), [])

    with pytest.raises(IntegrityError, match="ck_practice_attempts_naturalness"):
        await make_practice_attempt(db_session, practice_round, naturalness="weird")


@pytest.mark.parametrize(
    "recording",
    [
        {"recording_id": uuid.uuid4()},
        {"recording_id": uuid.uuid4(), "recording_mime_type": "audio/mp4"},
        {"recording_mime_type": "audio/mp4", "recording_size_bytes": 10, "recorded_at": NOW},
    ],
)
async def test_recording_columns_are_all_or_none(
    db_session: AsyncSession, recording: dict[str, object]
) -> None:
    practice_round = await make_practice_round(db_session, await _user(db_session), [])

    with pytest.raises(IntegrityError, match="ck_practice_attempts_recording_all_or_none"):
        await make_practice_attempt(db_session, practice_round, **recording)


async def test_full_recording_is_accepted(db_session: AsyncSession) -> None:
    practice_round = await make_practice_round(db_session, await _user(db_session), [])

    attempt = await make_practice_attempt(
        db_session,
        practice_round,
        recording_id=uuid.uuid4(),
        recording_mime_type="audio/webm",
        recording_size_bytes=240_000,
        recorded_at=NOW,
    )

    assert attempt.recording_mime_type == "audio/webm"


async def test_recording_id_is_unique(db_session: AsyncSession) -> None:
    practice_round = await make_practice_round(db_session, await _user(db_session), [])
    recording = {
        "recording_id": uuid.uuid4(),
        "recording_mime_type": "audio/mp4",
        "recording_size_bytes": 10,
        "recorded_at": NOW,
    }
    await make_practice_attempt(db_session, practice_round, **recording)

    with pytest.raises(IntegrityError, match="uq_practice_attempts_recording_id"):
        await make_practice_attempt(db_session, practice_round, **recording)


@pytest.mark.parametrize(
    "operation",
    [ProviderOperation.EVALUATE_SENTENCE, ProviderOperation.EVALUATE_SENTENCE_REPAIR],
)
async def test_call_log_accepts_sentence_evaluation(
    db_session: AsyncSession, operation: ProviderOperation
) -> None:
    user = await _user(db_session)
    db_session.add(
        ProviderCallLog(
            user_id=user.id,
            processing_id=uuid.uuid4(),
            provider="gemini",
            model="gemini-3.5-flash-lite",
            operation=operation.value,
            input_tokens=500,
            output_tokens=200,
            latency_ms=1200,
            estimated_cost_usd=Decimal("0.00012"),
            success=True,
            created_at=NOW,
        )
    )
    await db_session.flush()

    assert await db_session.scalar(select(ProviderCallLog.operation)) == operation.value


async def test_call_log_still_refuses_unknown_operation(db_session: AsyncSession) -> None:
    user = await _user(db_session)

    with pytest.raises(IntegrityError, match="ck_provider_call_logs_operation"):
        await db_session.execute(
            text(
                "INSERT INTO provider_call_logs (id, user_id, processing_id, provider, model,"
                " operation, latency_ms, estimated_cost_usd, success)"
                " VALUES (:id, :u, :p, 'x', 'x', 'evaluate_other', 1, 0, true)"
            ),
            {"id": uuid.uuid4(), "u": user.id, "p": uuid.uuid4()},
        )
