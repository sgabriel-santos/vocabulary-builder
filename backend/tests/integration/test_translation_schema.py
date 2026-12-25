import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import (
    Occurrence,
    OccurrenceTranslation,
    ProviderCallLog,
    Term,
    User,
)
from app.domain.enrichment import ProviderOperation
from app.domain.exercises import MaterialStatus
from tests.factories import make_occurrence_translation, make_term

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


async def _occurrence(db: AsyncSession) -> tuple[Term, Occurrence]:
    user = User(email="translation@example.com", password_hash="x")
    db.add(user)
    await db.flush()
    term = await make_term(db, user, "give up")
    occurrence = Occurrence(
        term_id=term.id,
        original_text="give up",
        context_sentence="Don't give up now.",
        captured_at=NOW,
    )
    db.add(occurrence)
    await db.flush()
    return term, occurrence


async def _count(db: AsyncSession) -> int:
    return await db.scalar(select(func.count()).select_from(OccurrenceTranslation)) or 0


async def test_one_translation_per_occurrence(db_session: AsyncSession) -> None:
    _, occurrence = await _occurrence(db_session)
    await make_occurrence_translation(db_session, occurrence)

    with pytest.raises(IntegrityError, match="uq_occurrence_translations_occurrence_id"):
        await make_occurrence_translation(db_session, occurrence)


@pytest.mark.parametrize("target", ["occurrence", "term"])
async def test_deleting_owner_cascades_the_translation(
    db_session: AsyncSession, target: str
) -> None:
    term, occurrence = await _occurrence(db_session)
    await make_occurrence_translation(db_session, occurrence)

    await db_session.delete(occurrence if target == "occurrence" else term)
    await db_session.flush()

    assert await _count(db_session) == 0


async def test_ready_requires_the_translation(db_session: AsyncSession) -> None:
    _, occurrence = await _occurrence(db_session)

    with pytest.raises(IntegrityError, match="ck_occurrence_translations_ready_has_translation"):
        await make_occurrence_translation(db_session, occurrence, translation_pt=None)


async def test_pending_row_has_no_translation_and_no_failed_days(
    db_session: AsyncSession,
) -> None:
    _, occurrence = await _occurrence(db_session)

    row = await make_occurrence_translation(db_session, occurrence, status=MaterialStatus.PENDING)

    assert row.translation_pt is None
    assert row.failed_days == 0


@pytest.mark.parametrize(
    "operation",
    [ProviderOperation.TRANSLATE_CONTEXT, ProviderOperation.TRANSLATE_CONTEXT_REPAIR],
)
async def test_log_accepts_translation_operations(
    db_session: AsyncSession, operation: ProviderOperation
) -> None:
    term, _ = await _occurrence(db_session)
    db_session.add(
        ProviderCallLog(
            user_id=term.user_id,
            term_id=term.id,
            processing_id=uuid.uuid4(),
            provider="fake",
            model="fake-model",
            operation=operation.value,
            latency_ms=1,
            estimated_cost_usd=0,
            success=True,
        )
    )

    await db_session.flush()
