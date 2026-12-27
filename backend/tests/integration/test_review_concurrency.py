"""Notas simultâneas no mesmo cartão (RN-011, §5.4 do blueprint)."""

import asyncio
from collections.abc import AsyncIterator
from decimal import Decimal

import pytest_asyncio
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from app.adapters.db.models import Card, ReviewLog, StudyDay, User
from app.adapters.scheduling.fsrs_scheduler import FsrsScheduler
from app.application.review.errors import CardStale
from app.application.review.grade import grade_card
from app.domain.audio import AudioConfig
from app.domain.enrichment import BUSINESS_TZ
from app.domain.exercises import ExerciseConfig
from app.domain.languages import Language
from app.domain.review import Rating
from app.domain.terms import TermStatus
from tests.factories import make_card, make_enrichment, make_term, make_user_language
from tests.fakes.clock import FakeClock

_AUDIO = AudioConfig(
    voices={Language.EN: "en-US-Chirp3-HD-Achird", Language.KO: None},
    usd_per_mchar=Decimal("30"),
    free_chars_per_month=900_000,
    stop_at_free_tier=True,
    retry_base_seconds=0,
    config_error_pause_seconds=0,
)


@pytest_asyncio.fixture
async def committed_card(engine: AsyncEngine, fake_clock: FakeClock) -> AsyncIterator[Card]:
    """Cartão commitado de verdade (fora da transação com rollback); removido no fim."""
    sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
    async with sessionmaker() as db:
        user = User(email="review-concurrency@example.com", password_hash="x")
        db.add(user)
        await db.flush()
        await make_user_language(db, user)
        term = await make_term(db, user, "give up")
        term.status = TermStatus.READY
        await make_enrichment(db, term)
        card = await make_card(db, term, due_at=fake_clock.now())
        await db.commit()
    try:
        yield card
    finally:
        async with sessionmaker() as db:
            await db.execute(delete(User).where(User.id == card.user_id))
            await db.commit()


async def test_concurrent_grades_accept_only_one(
    engine: AsyncEngine, committed_card: Card, fake_clock: FakeClock
) -> None:
    sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
    scheduler = FsrsScheduler()

    async def _grade(rating: Rating) -> str:
        async with sessionmaker() as db:
            try:
                await grade_card(
                    db,
                    scheduler,
                    fake_clock.now(),
                    user_id=committed_card.user_id,
                    card_id=committed_card.id,
                    rating=rating,
                    tz=BUSINESS_TZ,
                    duration_ms=1000,
                    version=committed_card.version,
                    exercise_config=ExerciseConfig(),
                    audio_config=_AUDIO,
                )
            except CardStale:
                return "stale"
            return "ok"

    results = await asyncio.gather(_grade(Rating.GOOD), _grade(Rating.AGAIN))

    assert sorted(results) == ["ok", "stale"]
    async with sessionmaker() as db:
        version = await db.scalar(select(Card.version).where(Card.id == committed_card.id))
        logs = await db.scalar(
            select(func.count())
            .select_from(ReviewLog)
            .where(ReviewLog.card_id == committed_card.id)
        )
    assert (version, logs) == (2, 1)


async def test_simultaneous_grades_of_two_cards_add_up_on_one_day(
    engine: AsyncEngine, committed_card: Card, fake_clock: FakeClock
) -> None:
    sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
    async with sessionmaker() as db:
        user = await db.get_one(User, committed_card.user_id)
        term = await make_term(db, user, "grumpy")
        term.status = TermStatus.READY
        await make_enrichment(db, term)
        other = await make_card(db, term, due_at=fake_clock.now())
        await db.commit()

    async def _grade(card: Card) -> None:
        async with sessionmaker() as db:
            await grade_card(
                db,
                FsrsScheduler(),
                fake_clock.now(),
                user_id=card.user_id,
                card_id=card.id,
                rating=Rating.GOOD,
                tz=BUSINESS_TZ,
                duration_ms=1000,
                version=1,
                audio_config=_AUDIO,
                exercise_config=ExerciseConfig(),
            )

    await asyncio.gather(_grade(committed_card), _grade(other))

    async with sessionmaker() as db:
        counts = await db.scalars(
            select(StudyDay.activity_count).where(StudyDay.user_id == committed_card.user_id)
        )
        assert list(counts) == [2]
