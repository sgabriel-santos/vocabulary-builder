"""Limite global, limite da pessoa e suspensão nas quatro filas (RF-010, RN-009 a RN-011)."""

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Occurrence, ServiceLimits, User
from app.application.audio.process import claim_next_audio
from app.application.enrichment.budget import budget_status
from app.application.enrichment.process import ProcessingConfig, claim_next, run_processing
from app.application.exercises.process import claim_next_material
from app.application.translations.process import claim_next_translation
from app.domain.ai_limits import AiBlock
from app.domain.audio import AudioConfig
from app.domain.exercises import MaterialStatus
from app.domain.languages import Language
from app.domain.terms import TermStatus
from app.ports.llm import LLMTransientError
from tests.factories import (
    make_audio_clip,
    make_call_log,
    make_card,
    make_enrichment,
    make_occurrence_translation,
    make_service_limits,
    make_term,
    make_term_distractors,
    set_daily_limit,
)
from tests.fakes.clock import FakeClock
from tests.fakes.llm import FakeLLMProvider

CONFIG = ProcessingConfig(Decimal("0.10"), Decimal("0.40"), retry_base_seconds=0)
# 12:00 em Brasília.
NOW = datetime(2026, 12, 15, 15, tzinfo=UTC)
# Meia-noite de 1º de janeiro em Brasília.
NEXT_MONTH = datetime(2027, 1, 1, 3, tzinfo=UTC)
AUDIO = AudioConfig(
    voices={Language.EN: "en-US-Chirp3-HD-Achird", Language.KO: None},
    usd_per_mchar=Decimal("30"),
    free_chars_per_month=900_000,
    stop_at_free_tier=False,
    retry_base_seconds=0,
    config_error_pause_seconds=600,
)


async def _user(db: AsyncSession, email: str = "limits@example.com", **fields: object) -> User:
    user = User(email=email, password_hash="x", **fields)
    db.add(user)
    await db.flush()
    return user


async def _enrichment_queue(db: AsyncSession, user: User) -> None:
    term = await make_term(db, user, "give up")
    term.status = TermStatus.PENDING
    term.queued_at = NOW
    await db.flush()


async def _translation_queue(db: AsyncSession, user: User) -> None:
    term = await make_term(db, user, "give up", occurrences=1, context_sentence="Never give up.")
    term.status = TermStatus.READY
    await make_enrichment(db, term)
    occurrence = await db.scalar(select(Occurrence).where(Occurrence.term_id == term.id))
    assert occurrence is not None
    await make_occurrence_translation(db, occurrence, status=MaterialStatus.PENDING)


async def _material_queue(db: AsyncSession, user: User) -> None:
    term = await make_term(db, user, "give up")
    term.status = TermStatus.READY
    await make_enrichment(db, term)
    await make_card(db, term, due_at=NOW)
    await make_term_distractors(db, term, status=MaterialStatus.PENDING)


async def _audio_queue(db: AsyncSession, user: User) -> None:
    await make_audio_clip(db, user, "give up")


Claim = Callable[[AsyncSession, datetime], Awaitable[object]]
Fill = Callable[[AsyncSession, User], Awaitable[None]]


async def _claim_audio(db: AsyncSession, now: datetime) -> object:
    return await claim_next_audio(db, now, AUDIO)


QUEUES = pytest.mark.parametrize(
    ("fill", "claim"),
    [
        (_enrichment_queue, claim_next),
        (_translation_queue, claim_next_translation),
        (_material_queue, claim_next_material),
        (_audio_queue, _claim_audio),
    ],
    ids=["enrichment", "translation", "material", "audio"],
)


@QUEUES
async def test_spending_of_another_account_stops_the_queue_until_the_limit_rises(
    db_session: AsyncSession, fill: Fill, claim: Claim
) -> None:
    user = await _user(db_session)
    other = await _user(db_session, "spender@example.com")
    await fill(db_session, user)
    await make_service_limits(db_session, "1.00")
    await make_call_log(db_session, other, "1.00", NOW - timedelta(days=3))

    assert await claim(db_session, NOW) is None

    await make_service_limits(db_session, "1.01")
    assert await claim(db_session, NOW) is not None


@QUEUES
async def test_global_limit_is_released_on_the_next_month(
    db_session: AsyncSession, fill: Fill, claim: Claim
) -> None:
    user = await _user(db_session)
    await fill(db_session, user)
    await make_service_limits(db_session, "1.00")
    await make_call_log(db_session, user, "1.00", NEXT_MONTH - timedelta(seconds=1))

    assert await claim(db_session, NEXT_MONTH - timedelta(seconds=1)) is None
    assert await claim(db_session, NEXT_MONTH) is not None


@QUEUES
async def test_person_limit_stops_only_that_account_until_the_next_day(
    db_session: AsyncSession, fill: Fill, claim: Claim
) -> None:
    user = await _user(db_session)
    await fill(db_session, user)
    await make_call_log(db_session, user, "0.20", NOW)

    assert await claim(db_session, NOW) is None
    assert await claim(db_session, NOW + timedelta(days=1)) is not None


@QUEUES
async def test_another_account_is_not_stopped_by_a_person_limit(
    db_session: AsyncSession, fill: Fill, claim: Claim
) -> None:
    spender = await _user(db_session, "spender@example.com")
    await make_call_log(db_session, spender, "0.20", NOW)
    await fill(db_session, spender)
    await fill(db_session, await _user(db_session))

    assert await claim(db_session, NOW) is not None
    # O item que resta é o da conta no limite.
    assert await claim(db_session, NOW) is None


@QUEUES
async def test_suspended_account_is_skipped(
    db_session: AsyncSession, fill: Fill, claim: Claim
) -> None:
    await fill(db_session, await _user(db_session, suspended_at=NOW))

    assert await claim(db_session, NOW) is None


async def test_global_limit_reached_between_attempts_returns_term_to_queue(
    db_session: AsyncSession,
) -> None:
    user = await _user(db_session)
    await _enrichment_queue(db_session, user)
    claimed = await claim_next(db_session, NOW)
    assert claimed is not None
    await make_service_limits(db_session, "0.01")
    # 100.000 tokens de entrada a US$ 0,10/M = US$ 0,01: atinge o limite global.
    llm = FakeLLMProvider([LLMTransientError("503", "unavailable", input_tokens=100_000)])

    outcome = await run_processing(db_session, claimed, llm, FakeClock(NOW), CONFIG)

    assert outcome is None
    assert len(llm.calls) == 1
    assert await claim_next(db_session, NOW) is None
    await make_service_limits(db_session, "20")
    assert await claim_next(db_session, NOW) is not None


async def test_missing_global_row_uses_the_default(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    row = await db_session.scalar(select(ServiceLimits))
    await db_session.delete(row)
    await db_session.flush()
    await _enrichment_queue(db_session, user)

    status = await budget_status(db_session, user.id, NOW)

    assert (status.month_limit, status.block) == (Decimal("20.00"), None)
    assert await claim_next(db_session, NOW) is not None
    await make_call_log(db_session, user, "20.00", NOW)
    assert (await budget_status(db_session, user.id, NOW)).block is AiBlock.PAUSED


@QUEUES
async def test_raising_the_person_limit_releases_the_queue(
    db_session: AsyncSession, fill: Fill, claim: Claim
) -> None:
    user = await _user(db_session)
    await fill(db_session, user)
    await make_call_log(db_session, user, "0.20", NOW)
    assert await claim(db_session, NOW) is None

    await set_daily_limit(db_session, user, "0.30")

    assert await claim(db_session, NOW) is not None
