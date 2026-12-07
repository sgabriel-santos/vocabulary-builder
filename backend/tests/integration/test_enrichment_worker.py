"""Unidade de trabalho do enriquecimento (RF-001, RN-013, RN-014, recuperação após queda).

O laço do worker é testado em `test_worker_loop.py`.
"""

import asyncio
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import ProviderCallLog, Term, User, UserSettings
from app.application.enrichment.process import ProcessingConfig
from app.domain.terms import TermStatus
from app.workers.enrichment import process_next, reset_interrupted
from tests.factories import make_term, single_session_factory
from tests.fakes.clock import FakeClock
from tests.fakes.llm import FakeLLMProvider, enrichment_result

CONFIG = ProcessingConfig(Decimal("0.10"), Decimal("0.40"), retry_base_seconds=0)
QUEUED_AT = datetime(2025, 12, 1, 12, tzinfo=UTC)


async def _term(
    db: AsyncSession, text: str, *, status: TermStatus = TermStatus.PENDING, **kwargs: Any
) -> uuid.UUID:
    user = await db.scalar(select(User).where(User.email == "worker@example.com"))
    if user is None:
        user = User(email="worker@example.com", password_hash="x")
        db.add(user)
        await db.flush()
    term = await make_term(db, user, text)
    term.status = status
    term.queued_at = kwargs.get("queued_at", QUEUED_AT)
    term.processing_id = kwargs.get("processing_id")
    await db.commit()
    return term.id


async def _status(db: AsyncSession, term_id: uuid.UUID) -> Term:
    term = await db.scalar(
        select(Term).where(Term.id == term_id).execution_options(populate_existing=True)
    )
    assert term is not None
    return term


async def _wait_until(condition: Callable[[], bool]) -> None:
    for _ in range(500):
        if condition():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("condition not met within 5 s")


async def test_reset_returns_interrupted_terms_to_their_queue_position(
    db_session: AsyncSession,
) -> None:
    term_id = await _term(
        db_session, "give up", status=TermStatus.ENRICHING, processing_id=uuid.uuid4()
    )

    assert await reset_interrupted(db_session) == 1

    term = await _status(db_session, term_id)
    assert (term.status, term.queued_at, term.processing_id) == (
        TermStatus.PENDING,
        QUEUED_AT,
        None,
    )


async def test_process_next_handles_one_term(
    db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    term_id = await _term(db_session, "give up")
    llm = FakeLLMProvider([enrichment_result()])

    assert await process_next(single_session_factory(db_session), llm, fake_clock, CONFIG) is True
    assert await process_next(single_session_factory(db_session), llm, fake_clock, CONFIG) is False
    assert (await _status(db_session, term_id)).status == TermStatus.READY


async def test_next_day_releases_terms_held_by_the_daily_limit(
    db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    term_id = await _term(db_session, "give up")
    user_id = (await _status(db_session, term_id)).user_id
    db_session.add(UserSettings(user_id=user_id, daily_cost_limit_usd=Decimal("0.01")))
    db_session.add(
        ProviderCallLog(
            user_id=user_id,
            processing_id=uuid.uuid4(),
            provider="fake",
            model="fake-model",
            operation="enrich_term",
            latency_ms=800,
            estimated_cost_usd=Decimal("0.01"),
            success=True,
            created_at=fake_clock.now(),
        )
    )
    await db_session.commit()
    llm = FakeLLMProvider([enrichment_result()])

    assert await process_next(single_session_factory(db_session), llm, fake_clock, CONFIG) is False

    fake_clock.advance(timedelta(days=1))

    assert await process_next(single_session_factory(db_session), llm, fake_clock, CONFIG) is True
    assert (await _status(db_session, term_id)).status == TermStatus.READY
