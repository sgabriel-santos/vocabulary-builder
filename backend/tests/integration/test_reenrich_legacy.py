"""Reprocessamento em lote: prompt v1 (RF-019 da E3) e por idioma (FRD da F-21, §12)."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Term, User
from app.application.enrichment.reenrich_legacy import enqueue_legacy, estimate_legacy, find_legacy
from app.domain.enrichment import ProcessingOutcome
from app.domain.languages import Language
from app.domain.terms import TermStatus
from tests.factories import make_call_log, make_enrichment, make_term
from tests.fakes.clock import FakeClock

T0 = datetime(2025, 11, 1, tzinfo=UTC)


async def _user(db: AsyncSession, email: str = "legacy@example.com") -> User:
    user = User(email=email, password_hash="x")
    db.add(user)
    await db.flush()
    return user


async def _term(
    db: AsyncSession,
    user: User,
    text: str,
    *,
    status: TermStatus = TermStatus.READY,
    prompt_version: str | None = "enrich_term.v1",
    edited: bool = False,
    minutes: int = 0,
    language: Language = Language.EN,
) -> Term:
    term = await make_term(
        db, user, text, language=language, created_at=T0 + timedelta(minutes=minutes)
    )
    term.status = status
    term.queued_at = T0
    if prompt_version is not None:
        await make_enrichment(db, term, prompt_version=prompt_version, edited=edited)
    await db.flush()
    return term


async def _statuses(db: AsyncSession, user: User) -> dict[str, tuple[str, datetime | None]]:
    rows = await db.execute(
        select(Term.text, Term.status, Term.queued_at)
        .where(Term.user_id == user.id)
        .execution_options(populate_existing=True)
    )
    return {text: (status, queued_at) for text, status, queued_at in rows}


async def _scenario(db: AsyncSession, user: User) -> None:
    await _term(db, user, "legacy b", minutes=2)
    await _term(db, user, "legacy a", minutes=1)
    await _term(db, user, "edited", edited=True)
    await _term(db, user, "current", prompt_version="enrich_term.v2")
    await _term(db, user, "failed", status=TermStatus.FAILED)
    await _term(db, user, "pending", status=TermStatus.PENDING)
    await _term(db, user, "unrecognized", status=TermStatus.UNRECOGNIZED, prompt_version=None)


async def test_enqueues_only_ready_unedited_v1_terms_at_the_end_of_the_queue(
    db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    user = await _user(db_session)
    await _scenario(db_session, user)

    enqueued = await enqueue_legacy(db_session, fake_clock)

    assert enqueued == 2
    now = fake_clock.now()
    assert await _statuses(db_session, user) == {
        "legacy a": (TermStatus.PENDING, now),
        "legacy b": (TermStatus.PENDING, now),
        "edited": (TermStatus.READY, T0),
        "current": (TermStatus.READY, T0),
        "failed": (TermStatus.FAILED, T0),
        "pending": (TermStatus.PENDING, T0),
        "unrecognized": (TermStatus.UNRECOGNIZED, T0),
    }


async def test_second_run_enqueues_nothing(db_session: AsyncSession, fake_clock: FakeClock) -> None:
    user = await _user(db_session)
    await _scenario(db_session, user)
    await enqueue_legacy(db_session, fake_clock)
    fake_clock.advance(timedelta(minutes=5))

    assert await enqueue_legacy(db_session, fake_clock) == 0
    assert (await _statuses(db_session, user))["legacy a"] == (
        TermStatus.PENDING,
        fake_clock.now() - timedelta(minutes=5),
    )


async def test_dry_run_counts_and_estimates_without_changes(
    db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    user = await _user(db_session)
    await _scenario(db_session, user)
    yesterday = fake_clock.now() - timedelta(days=1)
    await make_call_log(db_session, user, "0.0004", yesterday, outcome=ProcessingOutcome.READY)
    await make_call_log(db_session, user, "0.0006", yesterday, outcome=ProcessingOutcome.READY)
    before = await _statuses(db_session, user)

    estimate = await estimate_legacy(db_session, fake_clock.now())

    assert (estimate.count, estimate.cost_usd) == (2, Decimal("0.001"))
    assert await _statuses(db_session, user) == before


async def test_estimate_sums_users_and_is_unknown_without_average_cost(
    db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    user = await _user(db_session)
    other = await _user(db_session, "other-legacy@example.com")
    await _term(db_session, user, "mine")
    await _term(db_session, other, "theirs")
    yesterday = fake_clock.now() - timedelta(days=1)
    await make_call_log(db_session, user, "0.0005", yesterday, outcome=ProcessingOutcome.READY)

    estimate = await estimate_legacy(db_session, fake_clock.now())
    assert (estimate.count, estimate.cost_usd) == (2, None)

    await make_call_log(db_session, other, "0.0003", yesterday, outcome=ProcessingOutcome.READY)

    estimate = await estimate_legacy(db_session, fake_clock.now())
    assert (estimate.count, estimate.cost_usd) == (2, Decimal("0.0008"))


async def _language_scenario(db: AsyncSession, user: User) -> None:
    await _term(db, user, "먹다", language=Language.KO, prompt_version="enrich_term.v3.ko")
    await _term(db, user, "질투", language=Language.KO, prompt_version="enrich_term.v5.ko")
    await _term(
        db, user, "소중하다", language=Language.KO, prompt_version="enrich_term.v3.ko", edited=True
    )
    await _term(db, user, "give up", prompt_version="enrich_term.v3.en")
    await _term(db, user, "run", prompt_version="enrich_term.v1")


async def test_language_enqueues_only_its_terms_outside_the_current_prompt(
    db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    user = await _user(db_session)
    other = await _user(db_session, "other-language@example.com")
    await _language_scenario(db_session, user)
    await _term(db_session, other, "사과", language=Language.KO, prompt_version="enrich_term.v3.ko")

    assert (await estimate_legacy(db_session, fake_clock.now(), Language.KO)).count == 2
    enqueued = await enqueue_legacy(db_session, fake_clock, Language.KO)

    assert enqueued == 2
    now = fake_clock.now()
    assert await _statuses(db_session, user) == {
        "먹다": (TermStatus.PENDING, now),
        "질투": (TermStatus.READY, T0),
        "소중하다": (TermStatus.READY, T0),
        "give up": (TermStatus.READY, T0),
        "run": (TermStatus.READY, T0),
    }
    assert (await _statuses(db_session, other))["사과"] == (TermStatus.PENDING, now)
    assert await enqueue_legacy(db_session, fake_clock, Language.KO) == 0


async def test_without_language_keeps_the_v1_behavior(
    db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    user = await _user(db_session)
    await _language_scenario(db_session, user)

    assert await enqueue_legacy(db_session, fake_clock) == 1
    assert (await _statuses(db_session, user))["run"][0] == TermStatus.PENDING


async def test_both_current_versions_are_left_out(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    await _term(db_session, user, "old", prompt_version="enrich_term.v4.en")
    await _term(db_session, user, "base", prompt_version="enrich_term.v5.en")
    await _term(db_session, user, "intent", prompt_version="enrich_term.v5.en.intent1")

    found = await find_legacy(db_session, Language.EN)

    texts = await db_session.scalars(
        select(Term.text).where(Term.id.in_([term_id for term_id, _ in found]))
    )
    assert list(texts) == ["old"]
