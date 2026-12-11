"""Elegibilidade, rodadas recentes e sentidos do sorteio (RN-001 a RN-003, RF-006)."""

import random
from datetime import timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Term, User, UserSettings
from app.application.practice.draw import draw, eligible_candidates, recent_term_ids
from app.application.practice.dto import SenseView
from app.domain.languages import Language
from app.domain.review import Mastery, Phase
from tests.factories import (
    DEFAULT_CREATED_AT,
    make_card,
    make_enrichment,
    make_practice_round,
    make_term,
    make_user_language,
)


def _rng(seed: int) -> random.Random:
    return random.Random(seed)  # noqa: S311 - sorteio reproduzível, não segredo


async def _user(db: AsyncSession, email: str = "draw@example.com") -> User:
    user = User(email=email, password_hash="x")
    db.add(user)
    await db.flush()
    return user


def _reviewed(**overrides: Any) -> dict[str, Any]:
    fields: dict[str, Any] = {
        "phase": Phase.REVIEW,
        "step": None,
        "stability": 5.0,
        "difficulty": 5.0,
        "reps": 3,
        "lapses": 0,
    }
    return fields | overrides


async def _term(db: AsyncSession, user: User, text: str, **card: Any) -> Term:
    term = await make_term(db, user, text)
    await make_card(db, term, **card)
    return term


async def test_only_started_unsuspended_cards_are_eligible(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    reviewed = await _term(db_session, user, "give up", **_reviewed())
    learning = await _term(
        db_session, user, "grumpy", phase=Phase.LEARNING, step=1, stability=1.0, reps=1
    )
    await _term(db_session, user, "brand new")  # reps = 0
    await _term(db_session, user, "paused", **_reviewed(suspended=True))
    await make_term(db_session, user, "no card")

    candidates = await eligible_candidates(db_session, user.id, Language.EN)

    assert {c.term_id: c.mastery for c in candidates} == {
        reviewed.id: Mastery.REVIEW,
        learning.id: Mastery.LEARNING,
    }


async def test_mastery_uses_the_user_thresholds(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    db_session.add(UserSettings(user_id=user.id, leech_lapses=2, mastered_stability_days=30))
    leech = await _term(db_session, user, "leech", **_reviewed(lapses=2))
    review = await _term(db_session, user, "review", **_reviewed(stability=25.0))
    mastered = await _term(db_session, user, "mastered", **_reviewed(stability=30.0))

    candidates = await eligible_candidates(db_session, user.id, Language.EN)

    assert {c.term_id: c.mastery for c in candidates} == {
        leech.id: Mastery.LEECH,
        review.id: Mastery.REVIEW,
        mastered.id: Mastery.MASTERED,
    }


async def test_other_users_terms_are_never_candidates(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    other = await _user(db_session, "other-draw@example.com")
    await _term(db_session, other, "give up", **_reviewed())

    assert await eligible_candidates(db_session, user.id, Language.EN) == []


async def test_recent_ids_come_from_the_three_latest_rounds(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    terms = [await _term(db_session, user, f"term {i}", **_reviewed()) for i in range(5)]
    deleted = await _term(db_session, user, "deleted", **_reviewed())
    await make_practice_round(db_session, user, [terms[0]], created_at=DEFAULT_CREATED_AT)
    for day, chosen in enumerate([[terms[1]], [terms[2], deleted], [terms[3]]], start=1):
        await make_practice_round(
            db_session, user, chosen, created_at=DEFAULT_CREATED_AT + timedelta(days=day)
        )
    other = await _user(db_session, "other-recent@example.com")
    other_term = await _term(db_session, other, "theirs", **_reviewed())
    await make_practice_round(
        db_session, other, [other_term], created_at=DEFAULT_CREATED_AT + timedelta(days=9)
    )
    await db_session.delete(deleted)
    await db_session.flush()

    recent = await recent_term_ids(db_session, user.id, Language.EN)

    assert recent == {terms[1].id, terms[2].id, terms[3].id}


async def test_draw_returns_current_text_and_senses(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    enriched = await _term(db_session, user, "give up", **_reviewed())
    await make_enrichment(db_session, enriched)
    bare = await _term(db_session, user, "grumpy", **_reviewed())

    view = await draw(db_session, user.id, Language.EN, count=2, exclude_term_ids=[], rng=_rng(1))

    by_id = {t.id: t for t in view.terms}
    assert set(by_id) == {enriched.id, bare.id}
    assert by_id[enriched.id].text == "give up"
    assert by_id[enriched.id].senses == [
        SenseView("verb", "parar de tentar", "desistir"),
        SenseView("verb", "deixar um hábito", "largar"),
    ]
    assert by_id[bare.id].senses == []
    assert view.eligible_count == 2


async def test_draw_respects_exclusions_and_reports_all_eligible(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    kept = await _term(db_session, user, "give up", **_reviewed())
    excluded = await _term(db_session, user, "grumpy", **_reviewed())

    view = await draw(
        db_session, user.id, Language.EN, count=2, exclude_term_ids=[excluded.id], rng=_rng(1)
    )

    assert [t.id for t in view.terms] == [kept.id]
    assert view.eligible_count == 2


async def test_draw_with_no_eligible_terms(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    await _term(db_session, user, "brand new")

    view = await draw(db_session, user.id, Language.EN, count=3, exclude_term_ids=[], rng=_rng(1))

    assert view.terms == []
    assert view.eligible_count == 0


async def test_recent_terms_only_fill_missing_slots(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    fresh = await _term(db_session, user, "fresh", **_reviewed())
    recent = await _term(db_session, user, "recent", **_reviewed())
    await make_practice_round(db_session, user, [recent])

    one = await draw(db_session, user.id, Language.EN, count=1, exclude_term_ids=[], rng=_rng(3))
    two = await draw(db_session, user.id, Language.EN, count=2, exclude_term_ids=[], rng=_rng(3))

    assert [t.id for t in one.terms] == [fresh.id]
    assert [t.id for t in two.terms] == [fresh.id, recent.id]


async def test_eligible_and_recent_are_scoped_to_the_language(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    await make_user_language(db_session, user, Language.KO, active=False)
    english = await _term(db_session, user, "give up", **_reviewed())
    korean = await make_term(db_session, user, "사과", language=Language.KO)
    await make_card(db_session, korean, **_reviewed())
    await make_practice_round(db_session, user, [korean], language=Language.KO)

    en = await eligible_candidates(db_session, user.id, Language.EN)
    ko = await eligible_candidates(db_session, user.id, Language.KO)

    assert [c.term_id for c in en] == [english.id]
    assert [c.term_id for c in ko] == [korean.id]
    assert await recent_term_ids(db_session, user.id, Language.EN) == set()
    assert await recent_term_ids(db_session, user.id, Language.KO) == {korean.id}
