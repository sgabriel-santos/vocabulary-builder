"""Edição da frase no instante em que o worker grava a tradução (RN-011)."""

import asyncio
from collections.abc import AsyncIterator

import pytest_asyncio
from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.adapters.db.models import Occurrence, OccurrenceTranslation, User
from app.application.terms.update_occurrence import update_occurrence
from app.application.translations.process import (
    ClaimedTranslation,
    TranslationOutcome,
    _store,
    claim_next_translation,
)
from app.domain.exercises import MaterialStatus
from app.domain.terms import TermStatus
from tests.factories import (
    make_enrichment,
    make_occurrence_translation,
    make_term,
    make_user_language,
)
from tests.fakes.clock import FakeClock
from tests.fakes.llm import FakeLLMProvider


@pytest_asyncio.fixture
async def claimed(engine: AsyncEngine, fake_clock: FakeClock) -> AsyncIterator[ClaimedTranslation]:
    """Tradução reservada e commitada de verdade (fora da transação com rollback)."""
    sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
    async with sessionmaker() as db:
        user = User(email="translation-concurrency@example.com", password_hash="x")
        db.add(user)
        await db.flush()
        await make_user_language(db, user)
        term = await make_term(db, user, "give up", occurrences=1, context_sentence="Never.")
        term.status = TermStatus.READY
        await make_enrichment(db, term)
        occurrence = (
            await db.scalars(select(Occurrence).where(Occurrence.term_id == term.id))
        ).one()
        await make_occurrence_translation(db, occurrence, status=MaterialStatus.PENDING)
        await db.commit()
    try:
        async with sessionmaker() as db:
            found = await claim_next_translation(db, fake_clock.now())
        assert found is not None
        yield found
    finally:
        async with sessionmaker() as db:
            await db.execute(delete(User).where(User.id == user.id))
            await db.commit()


async def _wait_until_blocked(db: AsyncSession) -> None:
    query = text(
        "SELECT count(*) FROM pg_stat_activity "
        "WHERE datname = current_database() AND wait_event_type = 'Lock'"
    )
    async with asyncio.timeout(10):
        while not await db.scalar(query):
            await db.rollback()  # o pg_stat_activity é fixo dentro da transação
            await asyncio.sleep(0.01)


async def test_editing_while_the_worker_stores_does_not_deadlock(
    engine: AsyncEngine, claimed: ClaimedTranslation, fake_clock: FakeClock
) -> None:
    sessionmaker = async_sessionmaker(engine, expire_on_commit=False)

    async def _edit() -> None:
        async with sessionmaker() as db:
            await update_occurrence(
                db,
                user_id=claimed.user_id,
                term_id=claimed.term_id,
                occurrence_id=claimed.occurrence_id,
                context_sentence="I gave up.",
                source_url=None,
                source_timestamp=None,
            )

    async with sessionmaker() as worker, sessionmaker() as monitor:
        # A primeira trava de `_store`, tomada antes para a edição chegar no meio da gravação.
        await worker.execute(
            select(Occurrence.id)
            .where(Occurrence.id == claimed.occurrence_id)
            .with_for_update(read=True)
        )
        edit = asyncio.create_task(_edit())
        await _wait_until_blocked(monitor)
        outcome = await _store(worker, claimed, "Nunca.", FakeLLMProvider([]), fake_clock)
        await edit

    assert outcome is TranslationOutcome.READY
    async with sessionmaker() as db:
        rows = await db.scalar(
            select(func.count())
            .select_from(OccurrenceTranslation)
            .where(OccurrenceTranslation.occurrence_id == claimed.occurrence_id)
        )
    assert rows == 0
