"""Reconciliação da tradução das frases de contexto (RF-001 a RF-004, RN-001, RN-009)."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Occurrence, OccurrenceTranslation, Term, User
from app.application.translations.reconcile import reconcile_translations
from app.domain.exercises import MaterialStatus
from app.domain.languages import Language
from app.domain.terms import TermStatus
from tests.factories import make_card, make_enrichment, make_occurrence_translation, make_term

NOW = datetime(2026, 12, 7, 15, tzinfo=UTC)
YESTERDAY = NOW - timedelta(days=1)


async def _user(db: AsyncSession) -> User:
    user = User(email="translation@example.com", password_hash="x")
    db.add(user)
    await db.flush()
    return user


async def _occurrence(
    db: AsyncSession,
    user: User,
    text: str,
    sentence: str | None = "Never give up.",
    *,
    status: TermStatus = TermStatus.READY,
    enriched: bool = True,
    language: Language = Language.EN,
) -> Occurrence:
    term = await make_term(
        db, user, text, occurrences=1, context_sentence=sentence, language=language
    )
    term.status = status
    if enriched:
        await make_enrichment(db, term)
    occurrence = await db.scalar(select(Occurrence).where(Occurrence.term_id == term.id))
    assert occurrence is not None
    return occurrence


async def _rows(db: AsyncSession) -> list[OccurrenceTranslation]:
    rows = await db.scalars(select(OccurrenceTranslation).execution_options(populate_existing=True))
    return list(rows)


async def test_eligible_sentences_get_a_pending_row_once(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    english = await _occurrence(db_session, user, "give up")
    korean = await _occurrence(db_session, user, "먹다", "밥을 먹어요.", language=Language.KO)
    failed_reprocess = await _occurrence(db_session, user, "look after", status=TermStatus.FAILED)
    suspended = await _occurrence(db_session, user, "run into")
    term = await db_session.get(Term, suspended.term_id)
    assert term is not None
    await make_card(db_session, term, suspended=True)

    await reconcile_translations(db_session, NOW)
    await reconcile_translations(db_session, NOW)

    rows = await _rows(db_session)
    assert sorted(row.occurrence_id for row in rows) == sorted(
        o.id for o in (english, korean, failed_reprocess, suspended)
    )
    assert {(row.status, row.failed_days) for row in rows} == {("pending", 0)}


async def test_ineligible_sentences_are_ignored(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    await _occurrence(db_session, user, "none", None)
    await _occurrence(db_session, user, "blank", "  \n ")
    await _occurrence(db_session, user, "raw", enriched=False)
    await _occurrence(db_session, user, "queued", status=TermStatus.PENDING)
    await _occurrence(db_session, user, "working", status=TermStatus.ENRICHING)
    await _occurrence(db_session, user, "xyz", status=TermStatus.UNRECOGNIZED, enriched=False)

    await reconcile_translations(db_session, NOW)

    assert await _rows(db_session) == []


async def test_failed_rows_reopen_on_another_day_up_to_three_days(
    db_session: AsyncSession,
) -> None:
    user = await _user(db_session)
    cases = {
        "old": (1, YESTERDAY),
        "twice": (2, YESTERDAY),
        "exhausted": (3, YESTERDAY),
        "today": (1, NOW),
    }
    ids = {}
    for text, (failed_days, updated_at) in cases.items():
        occurrence = await _occurrence(db_session, user, text)
        await make_occurrence_translation(
            db_session,
            occurrence,
            status=MaterialStatus.FAILED,
            failed_days=failed_days,
            updated_at=updated_at,
        )
        ids[occurrence.id] = text

    await reconcile_translations(db_session, NOW)

    rows = {ids[row.occurrence_id]: row for row in await _rows(db_session)}
    assert {text: row.status for text, row in rows.items()} == {
        "old": "pending",
        "twice": "pending",
        "exhausted": "failed",
        "today": "failed",
    }
    assert rows["twice"].failed_days == 2


async def test_generating_and_ready_rows_are_untouched(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    for text, status in (("a", MaterialStatus.GENERATING), ("b", MaterialStatus.READY)):
        occurrence = await _occurrence(db_session, user, text)
        await make_occurrence_translation(
            db_session, occurrence, status=status, updated_at=YESTERDAY
        )

    await reconcile_translations(db_session, NOW)

    assert sorted(row.status for row in await _rows(db_session)) == ["generating", "ready"]
