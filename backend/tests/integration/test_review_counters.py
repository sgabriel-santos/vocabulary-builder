"""Contadores do dia da revisão (RN-007, RN-010)."""

import uuid
from datetime import UTC, date, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Card, User
from app.application.review.session import day_counters
from app.domain.enrichment import BUSINESS_TZ
from app.domain.languages import Language
from app.domain.review import DayCounters, Rating
from app.domain.time_zones import local_date
from tests.factories import make_card, make_review_log, make_term, make_user_language

# 09:00 em Brasília; o dia começou às 03:00 UTC.
NOW = datetime(2026, 12, 3, 12, tzinfo=UTC)
DAY_START = datetime(2026, 12, 3, 3, tzinfo=UTC)


async def _done(
    db: AsyncSession, user_id: uuid.UUID, now: datetime, language: Language
) -> DayCounters:
    """Só os contadores dos limites; os demais campos têm caso próprio."""
    counters = await day_counters(db, user_id, local_date(now, BUSINESS_TZ), language)
    return DayCounters(new_done=counters.new_done, reviews_done=counters.reviews_done)


async def _user(db: AsyncSession, email: str = "counters@example.com") -> User:
    user = User(email=email, password_hash="x")
    db.add(user)
    await db.flush()
    return user


async def _card(db: AsyncSession, user: User, text: str) -> Card:
    return await make_card(db, await make_term(db, user, text), reps=1)


async def test_no_reviews_today(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    card = await _card(db_session, user, "old")
    await make_review_log(db_session, card, DAY_START - timedelta(seconds=1))
    await make_review_log(db_session, card, DAY_START - timedelta(hours=5), was_new=True)

    assert await _done(db_session, user.id, NOW, Language.EN) == DayCounters(0, 0)


async def test_new_and_reviews_are_counted_once_per_card(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    review_a = await _card(db_session, user, "a")
    review_b = await _card(db_session, user, "b")
    new_card = await _card(db_session, user, "new")
    # Passos de minutos do mesmo cartão em revisão: conta uma vez.
    await make_review_log(db_session, review_a, DAY_START, rating=Rating.AGAIN)
    await make_review_log(db_session, review_a, DAY_START + timedelta(minutes=10))
    await make_review_log(db_session, review_b, DAY_START + timedelta(hours=1))
    # Cartão apresentado novo hoje: as notas seguintes contam só nos novos.
    await make_review_log(db_session, new_card, DAY_START + timedelta(hours=2), was_new=True)
    await make_review_log(db_session, new_card, DAY_START + timedelta(hours=2, minutes=10))
    await make_review_log(db_session, new_card, DAY_START + timedelta(hours=3))

    assert await _done(db_session, user.id, NOW, Language.EN) == DayCounters(1, 2)


async def test_day_rolls_over_at_midnight_in_brasilia(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    card = await _card(db_session, user, "late")
    await make_review_log(db_session, card, DAY_START - timedelta(minutes=1))
    await make_review_log(db_session, card, DAY_START - timedelta(minutes=2), was_new=True)

    before_midnight = DAY_START - timedelta(seconds=1)
    assert await _done(db_session, user.id, before_midnight, Language.EN) == DayCounters(1, 0)
    assert await _done(db_session, user.id, DAY_START, Language.EN) == DayCounters(0, 0)


async def test_answers_and_marks_of_the_day(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    goal = await _card(db_session, user, "goal")
    extra = await _card(db_session, user, "extra")
    await make_review_log(db_session, goal, DAY_START, rating=Rating.AGAIN)
    await make_review_log(db_session, goal, DAY_START + timedelta(minutes=10), rating=Rating.HARD)
    await make_review_log(db_session, extra, DAY_START + timedelta(hours=1), beyond_goal=True)
    await make_review_log(db_session, extra, DAY_START + timedelta(hours=2))

    counters = await day_counters(db_session, user.id, local_date(NOW, BUSINESS_TZ), Language.EN)

    assert counters.graded_ids == {goal.id, extra.id}
    assert counters.extra_ids == {extra.id}
    assert (counters.answers, counters.correct) == (4, 3)


async def test_counters_are_per_user(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    other = await _user(db_session, "other-counters@example.com")
    await make_review_log(db_session, await _card(db_session, other, "theirs"), DAY_START)

    assert await _done(db_session, user.id, NOW, Language.EN) == DayCounters(0, 0)


async def test_counters_are_per_language(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    await make_user_language(db_session, user, Language.KO, active=False)
    english = await _card(db_session, user, "english")
    korean = await make_card(
        db_session, await make_term(db_session, user, "사과", language=Language.KO), reps=1
    )
    await make_review_log(db_session, english, DAY_START, was_new=True)
    await make_review_log(db_session, korean, DAY_START + timedelta(hours=1))

    assert await _done(db_session, user.id, NOW, Language.EN) == DayCounters(1, 0)
    assert await _done(db_session, user.id, NOW, Language.KO) == DayCounters(0, 1)


async def test_counters_follow_the_recorded_study_day(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    today = date(2026, 12, 3)
    # O instante é o mesmo nos três: só o dia gravado na nota decide.
    days = {"today": today, "yesterday": date(2026, 12, 2), "ahead": date(2026, 12, 4)}
    for text, study_day in days.items():
        card = await _card(db_session, user, text)
        await make_review_log(db_session, card, NOW, study_day=study_day)

    counters = await day_counters(db_session, user.id, today, Language.EN)

    assert (counters.reviews_done, counters.answers) == (1, 1)


async def test_westward_switch_keeps_the_grades_of_the_repeated_day(
    db_session: AsyncSession,
) -> None:
    user = await _user(db_session)
    before = await _card(db_session, user, "before midnight")
    after = await _card(db_session, user, "after midnight")
    saturday, sunday = date(2026, 12, 5), date(2026, 12, 6)
    # 23:00 e 00:10 em Brasília; à 00:30 a conta passa para Manaus, onde ainda é sábado.
    await make_review_log(
        db_session, before, datetime(2026, 12, 6, 2, tzinfo=UTC), study_day=saturday
    )
    await make_review_log(
        db_session, after, datetime(2026, 12, 6, 3, 10, tzinfo=UTC), study_day=sunday
    )

    on_saturday = await day_counters(db_session, user.id, saturday, Language.EN)
    on_sunday = await day_counters(db_session, user.id, sunday, Language.EN)

    assert on_saturday.graded_ids == {before.id}
    assert on_sunday.graded_ids == {after.id}
