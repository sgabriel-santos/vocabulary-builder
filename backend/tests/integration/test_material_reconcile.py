"""Reconciliação do material dos exercícios (RF-015, RN-009 a RN-011, D4)."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import GapSentence, Term, TermDistractors, User
from app.application.exercises.reconcile import reconcile_material
from app.domain.exercises import ExerciseConfig, MaterialStatus
from app.domain.terms import TermStatus
from tests.factories import (
    make_card,
    make_card_in_tier,
    make_enrichment,
    make_gap_sentence,
    make_term,
    make_term_distractors,
)

NOW = datetime(2026, 12, 7, 15, tzinfo=UTC)
CONFIG = ExerciseConfig()


async def _user(db: AsyncSession) -> User:
    user = User(email="material@example.com", password_hash="x")
    db.add(user)
    await db.flush()
    return user


async def _term(
    db: AsyncSession, user: User, text: str = "give up", *, enriched: bool = True
) -> Term:
    term = await make_term(db, user, text)
    term.status = TermStatus.READY
    if enriched:
        await make_enrichment(db, term)
    return term


async def _run(db: AsyncSession) -> None:
    await reconcile_material(db, CONFIG, NOW)


async def _distractors(db: AsyncSession) -> list[TermDistractors]:
    rows = await db.scalars(select(TermDistractors).execution_options(populate_existing=True))
    return list(rows)


async def _gaps(db: AsyncSession) -> list[GapSentence]:
    rows = await db.scalars(select(GapSentence).execution_options(populate_existing=True))
    return list(rows)


async def _age(
    db: AsyncSession, model: type[TermDistractors] | type[GapSentence], when: datetime
) -> None:
    await db.execute(update(model).values(updated_at=when))
    db.expire_all()


async def test_new_card_gets_pending_distractors(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    term = await _term(db_session, user)
    await make_card(db_session, term)

    await _run(db_session)

    (row,) = await _distractors(db_session)
    assert (row.term_id, row.status, row.attempts, row.queued_at) == (
        term.id,
        "pending",
        0,
        NOW,
    )
    assert row.enrichment_revision == term.enrichment_revision
    assert await _gaps(db_session) == []


async def test_tier2_card_gets_nothing(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    term = await _term(db_session, user)
    await make_card_in_tier(db_session, term, 2)

    await _run(db_session)

    assert await _distractors(db_session) == []
    assert await _gaps(db_session) == []


async def test_suspended_card_gets_nothing(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    term = await _term(db_session, user)
    await make_card(db_session, term, suspended=True)

    await _run(db_session)

    assert await _distractors(db_session) == []


async def test_unrecognized_or_unenriched_term_gets_nothing(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    unrecognized = await _term(db_session, user, "asdf")
    unrecognized.status = TermStatus.UNRECOGNIZED
    await make_card(db_session, unrecognized)
    plain = await _term(db_session, user, "plain", enriched=False)
    await make_card(db_session, plain)

    await _run(db_session)

    assert await _distractors(db_session) == []


async def test_card_dropping_to_tier1_gets_pending(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    term = await _term(db_session, user)
    await make_card_in_tier(db_session, term, 1)

    await _run(db_session)

    (row,) = await _distractors(db_session)
    assert row.status == "pending"


async def test_ready_distractors_are_kept_outside_tier1(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    term = await _term(db_session, user)
    await make_card_in_tier(db_session, term, 3)
    ready = await make_term_distractors(db_session, term)

    await _run(db_session)

    (row,) = await _distractors(db_session)
    assert (row.id, row.status, row.options) == (ready.id, "ready", ready.options)


async def test_stale_ready_distractors_are_reopened_when_wanted(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    term = await _term(db_session, user)
    await make_card(db_session, term)
    ready = await make_term_distractors(db_session, term)
    term.enrichment_revision = 3
    await db_session.flush()

    await _run(db_session)

    (row,) = await _distractors(db_session)
    assert row.id == ready.id
    assert (row.status, row.enrichment_revision, row.options, row.model, row.ready_at) == (
        "pending",
        3,
        None,
        None,
        None,
    )


async def test_distractors_of_an_old_prompt_are_reopened_only_in_tier1(
    db_session: AsyncSession,
) -> None:
    user = await _user(db_session)
    versions = {"old": "distractors.v1.en", "current": "distractors.v2.en"}
    for text, version in versions.items():
        term = await _term(db_session, user, text)
        await make_card(db_session, term)
        await make_term_distractors(db_session, term, prompt_version=version)
    waiting = await _term(db_session, user, "waiting")
    await make_card_in_tier(db_session, waiting, 3)
    await make_term_distractors(db_session, waiting, prompt_version="distractors.v1.en")

    await _run(db_session)

    rows = await db_session.execute(
        select(Term.text, TermDistractors.status).join(Term, Term.id == TermDistractors.term_id)
    )
    assert {text: status for text, status in rows} == {
        "old": "pending",
        "current": "ready",
        "waiting": "ready",
    }


async def test_stale_distractors_are_deleted_when_not_wanted(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    term = await _term(db_session, user)
    await make_card_in_tier(db_session, term, 3)
    await make_term_distractors(db_session, term)
    term.enrichment_revision = 1
    await db_session.flush()

    await _run(db_session)

    assert await _distractors(db_session) == []


async def test_pending_distractors_of_card_that_left_tier1_are_deleted(
    db_session: AsyncSession,
) -> None:
    user = await _user(db_session)
    term = await _term(db_session, user)
    await make_card_in_tier(db_session, term, 2)
    await make_term_distractors(db_session, term, status=MaterialStatus.PENDING)

    await _run(db_session)

    assert await _distractors(db_session) == []


async def test_generating_is_never_deleted_or_reopened(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    wanted = await _term(db_session, user, "wanted")
    await make_card(db_session, wanted)
    gone = await _term(db_session, user, "gone")
    await make_card_in_tier(db_session, gone, 2)
    for term in (wanted, gone):
        await make_term_distractors(
            db_session,
            term,
            status=MaterialStatus.GENERATING,
            processing_id=term.id,
            enrichment_revision=term.enrichment_revision,
        )
        term.enrichment_revision = 5
    await db_session.flush()

    await _run(db_session)

    rows = await _distractors(db_session)
    assert len(rows) == 2
    assert {r.status for r in rows} == {"generating"}


async def test_failed_distractors_retry_only_after_the_day_changes(
    db_session: AsyncSession,
) -> None:
    user = await _user(db_session)
    term = await _term(db_session, user)
    await make_card(db_session, term)
    await make_term_distractors(
        db_session, term, status=MaterialStatus.FAILED, attempts=3, last_error_code="x"
    )

    await _age(db_session, TermDistractors, NOW)
    await _run(db_session)
    (row,) = await _distractors(db_session)
    assert row.status == "failed"

    await _age(db_session, TermDistractors, NOW - timedelta(days=1))
    await _run(db_session)
    (row,) = await _distractors(db_session)
    assert (row.status, row.attempts) == ("pending", 0)


async def test_tier3_card_without_sentence_gets_pending(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    term = await _term(db_session, user)
    card = await make_card_in_tier(db_session, term, 3)

    await _run(db_session)

    (row,) = await _gaps(db_session)
    assert (row.card_id, row.status, row.used_at, row.queued_at) == (card.id, "pending", None, NOW)
    assert row.enrichment_revision == term.enrichment_revision


async def test_unused_sentence_of_any_status_blocks_a_new_one(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    for text, status in [
        ("a", MaterialStatus.READY),
        ("b", MaterialStatus.PENDING),
        ("c", MaterialStatus.FAILED),
        ("d", MaterialStatus.GENERATING),
    ]:
        term = await _term(db_session, user, text)
        card = await make_card_in_tier(db_session, term, 3)
        extra = {"processing_id": card.id} if status is MaterialStatus.GENERATING else {}
        await make_gap_sentence(
            db_session, card, status=status, enrichment_revision=term.enrichment_revision, **extra
        )
    await _age(db_session, GapSentence, NOW)

    await _run(db_session)

    assert len(await _gaps(db_session)) == 4


async def test_card_with_only_used_sentences_gets_a_new_one(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    term = await _term(db_session, user)
    card = await make_card_in_tier(db_session, term, 3)
    used = await make_gap_sentence(db_session, card, used_at=NOW - timedelta(days=30))

    await _run(db_session)

    rows = await _gaps(db_session)
    assert len(rows) == 2
    (new,) = [r for r in rows if r.id != used.id]
    assert (new.status, new.used_at) == ("pending", None)


async def test_two_unused_sentences_after_undo_are_left_alone(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    term = await _term(db_session, user)
    card = await make_card_in_tier(db_session, term, 3)
    await make_gap_sentence(db_session, card, used_at=None)
    await make_gap_sentence(db_session, card, used_at=None)

    await _run(db_session)

    assert len(await _gaps(db_session)) == 2


async def test_stale_unused_sentence_is_replaced(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    term = await _term(db_session, user)
    card = await make_card_in_tier(db_session, term, 3)
    old = await make_gap_sentence(db_session, card)
    term.enrichment_revision = 2
    await db_session.flush()

    await _run(db_session)

    (row,) = await _gaps(db_session)
    assert row.id != old.id
    assert (row.status, row.enrichment_revision) == ("pending", 2)


async def test_stale_used_sentence_is_kept(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    term = await _term(db_session, user)
    card = await make_card_in_tier(db_session, term, 3)
    used = await make_gap_sentence(db_session, card, used_at=NOW - timedelta(days=1))
    term.enrichment_revision = 2
    await db_session.flush()

    await _run(db_session)

    assert used.id in {r.id for r in await _gaps(db_session)}


async def test_card_leaving_tier3_keeps_ready_and_drops_pending(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    ready_term = await _term(db_session, user, "ready")
    ready_card = await make_card_in_tier(db_session, ready_term, 2)
    ready = await make_gap_sentence(
        db_session, ready_card, enrichment_revision=ready_term.enrichment_revision
    )
    pending_term = await _term(db_session, user, "pending")
    pending_card = await make_card_in_tier(db_session, pending_term, 2)
    await make_gap_sentence(
        db_session,
        pending_card,
        status=MaterialStatus.PENDING,
        enrichment_revision=pending_term.enrichment_revision,
    )

    await _run(db_session)

    assert [r.id for r in await _gaps(db_session)] == [ready.id]


async def test_failed_sentence_retries_after_the_day_changes(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    term = await _term(db_session, user)
    card = await make_card_in_tier(db_session, term, 3)
    await make_gap_sentence(
        db_session,
        card,
        status=MaterialStatus.FAILED,
        attempts=3,
        enrichment_revision=term.enrichment_revision,
    )

    await _age(db_session, GapSentence, NOW)
    await _run(db_session)
    (row,) = await _gaps(db_session)
    assert row.status == "failed"

    await _age(db_session, GapSentence, NOW - timedelta(days=1))
    await _run(db_session)
    (row,) = await _gaps(db_session)
    assert (row.status, row.attempts) == ("pending", 0)


async def test_failed_sentence_of_unwanted_card_is_not_reopened(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    tier2_term = await _term(db_session, user, "tier2")
    tier2_card = await make_card_in_tier(db_session, tier2_term, 2)
    suspended_term = await _term(db_session, user, "suspended")
    suspended_card = await make_card_in_tier(db_session, suspended_term, 3)
    suspended_card.suspended = True
    for term, card in [(tier2_term, tier2_card), (suspended_term, suspended_card)]:
        await make_gap_sentence(
            db_session,
            card,
            status=MaterialStatus.FAILED,
            attempts=3,
            enrichment_revision=term.enrichment_revision,
        )
    await db_session.flush()
    await _age(db_session, GapSentence, NOW - timedelta(days=1))

    await _run(db_session)

    assert {r.status for r in await _gaps(db_session)} <= {"failed"}


async def test_reconcile_is_idempotent(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    t1 = await _term(db_session, user, "one")
    await make_card(db_session, t1)
    t3 = await _term(db_session, user, "three")
    await make_card_in_tier(db_session, t3, 3)

    await _run(db_session)
    first = sorted((str(r.id), r.status) for r in await _distractors(db_session)) + sorted(
        (str(r.id), r.status) for r in await _gaps(db_session)
    )
    await _run(db_session)
    second = sorted((str(r.id), r.status) for r in await _distractors(db_session)) + sorted(
        (str(r.id), r.status) for r in await _gaps(db_session)
    )

    assert first == second and len(first) == 2
