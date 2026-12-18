"""Revisão e prática recortadas pelo idioma ativo (F-21: RF-005, RN-003, RF-015)."""

import json
import random
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Card, PracticeRound, Term, User, UserLanguage
from app.api.deps import practice_llm_provider, practice_tts_provider
from app.application.languages.profile import add_language, switch_language
from app.core.container import get_random
from app.domain.enrichment import CefrLevel
from app.domain.languages import Language
from app.domain.review import Phase
from tests.factories import make_card, make_enrichment, make_review_log, make_term
from tests.fakes.clock import FakeClock
from tests.fakes.llm import FakeLLMProvider, fake_result
from tests.fakes.tts import FakeTTSProvider

SESSION = "/api/v1/review/session"
DRAWS = "/api/v1/practice/draws"
ATTEMPTS = "/api/v1/practice/attempts"
ROUNDS = "/api/v1/practice/rounds"
_REVIEWED: dict[str, Any] = {
    "phase": Phase.REVIEW,
    "step": None,
    "stability": 5.0,
    "difficulty": 5.0,
    "reps": 3,
}


async def _go_korean(db: AsyncSession, clock: FakeClock, user: User) -> None:
    await add_language(db, clock, user.id, Language.KO, CefrLevel.B1)
    await switch_language(db, clock, user.id, Language.KO)


async def _term(
    db: AsyncSession, user: User, text: str, language: Language = Language.EN, **card: Any
) -> Term:
    term = await make_term(db, user, text, language=language)
    await make_enrichment(db, term)
    await make_card(db, term, **card)
    return term


async def test_session_has_only_cards_of_the_active_language(
    auth_client: AsyncClient, db_session: AsyncSession, fake_clock: FakeClock, user: User
) -> None:
    english = await _term(db_session, user, "give up")
    korean = await _term(db_session, user, "사과", Language.KO)
    assert (await auth_client.get(SESSION)).json()["card"]["exercise"]["term"]["id"] == str(
        english.id
    )

    await _go_korean(db_session, fake_clock, user)
    body = (await auth_client.get(SESSION)).json()

    assert body["card"]["exercise"]["term"]["id"] == str(korean.id)
    assert body["summary"]["total"] == 1


async def test_new_card_limit_is_per_language(
    auth_client: AsyncClient, db_session: AsyncSession, fake_clock: FakeClock, user: User
) -> None:
    await _go_korean(db_session, fake_clock, user)
    await db_session.execute(
        update(UserLanguage)
        .where(UserLanguage.user_id == user.id, UserLanguage.language == "ko")
        .values(new_cards_per_day=2)
    )
    for i in range(3):
        await _term(db_session, user, f"한국어{i}", Language.KO)
    for i in range(10):
        english = await _term(db_session, user, f"word {i}", **_REVIEWED)
        await make_review_log(
            db_session, await _card(db_session, english), fake_clock.now(), was_new=True
        )

    body = (await auth_client.get(SESSION)).json()

    assert body["summary"]["new"] == 2


async def _card(db: AsyncSession, term: Term) -> Card:
    card = await db.scalar(select(Card).where(Card.term_id == term.id))
    assert card is not None
    return card


async def test_grade_returns_session_of_the_cards_language(
    auth_client: AsyncClient, db_session: AsyncSession, fake_clock: FakeClock, user: User
) -> None:
    english = await _term(db_session, user, "give up")
    other_english = await _term(db_session, user, "look up")
    await _term(db_session, user, "사과", Language.KO)
    await _go_korean(db_session, fake_clock, user)
    card = await _card(db_session, english)

    response = await auth_client.post(
        f"/api/v1/cards/{card.id}/reviews",
        json={"rating": "good", "duration_ms": 1000, "version": card.version},
    )

    assert response.status_code == 200
    session = response.json()["session"]
    assert session["card"]["exercise"]["term"]["id"] in {str(english.id), str(other_english.id)}


async def test_undo_returns_session_of_the_cards_language(
    auth_client: AsyncClient, db_session: AsyncSession, fake_clock: FakeClock, user: User
) -> None:
    english = await _term(db_session, user, "give up")
    for i in range(2):
        await _term(db_session, user, f"사과{i}", Language.KO)
    await _go_korean(db_session, fake_clock, user)
    card = await _card(db_session, english)
    graded = await auth_client.post(
        f"/api/v1/cards/{card.id}/reviews",
        json={"rating": "good", "duration_ms": 1000, "version": card.version},
    )

    response = await auth_client.post(f"/api/v1/reviews/{graded.json()['review_id']}/undo", json={})

    assert response.status_code == 200
    body = response.json()
    assert body["card"]["card_id"] == str(card.id)
    assert body["summary"]["total"] == 1


@pytest.fixture
def llm(app: FastAPI) -> FakeLLMProvider:
    llm = FakeLLMProvider()
    app.dependency_overrides[practice_llm_provider] = lambda: llm
    app.dependency_overrides[practice_tts_provider] = lambda: FakeTTSProvider()
    app.dependency_overrides[get_random] = lambda: random.Random(1)  # noqa: S311
    return llm


async def test_draw_has_only_terms_of_the_active_language(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    fake_clock: FakeClock,
    user: User,
    llm: FakeLLMProvider,
) -> None:
    for i in range(3):
        await _term(db_session, user, f"word {i}", **_REVIEWED)
    korean = [await _term(db_session, user, f"한{i}", Language.KO, **_REVIEWED) for i in range(2)]
    await _go_korean(db_session, fake_clock, user)

    body = (await auth_client.post(DRAWS, json={"count": 2})).json()

    assert {t["id"] for t in body["terms"]} == {str(t.id) for t in korean}
    assert body["eligible_count"] == 2


async def test_first_submit_with_mixed_languages_is_rejected(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    fake_clock: FakeClock,
    user: User,
    llm: FakeLLMProvider,
) -> None:
    english = await _term(db_session, user, "give up", **_REVIEWED)
    korean = await _term(db_session, user, "사과", Language.KO, **_REVIEWED)
    await _go_korean(db_session, fake_clock, user)

    response = await auth_client.post(
        ATTEMPTS, json={"term_ids": [str(english.id), str(korean.id)], "text": "Hi"}
    )

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "practice_request_invalid"
    assert llm.calls == []


async def test_round_language_history_and_level(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    fake_clock: FakeClock,
    user: User,
    llm: FakeLLMProvider,
) -> None:
    await _term(db_session, user, "give up", **_REVIEWED)
    korean = await _term(db_session, user, "사과", Language.KO, **_REVIEWED)
    await _go_korean(db_session, fake_clock, user)
    evaluation = {
        "terms": [{"term": 1, "verdict": "good", "sense_used": "maçã"}],
        "corrections": [],
        "suggested_text": "사과를 먹어요.",
        "naturalness": "natural",
        "comment_pt": "Ótimo.",
    }
    llm.add(fake_result(json.dumps(evaluation)))

    created = await auth_client.post(
        ATTEMPTS, json={"term_ids": [str(korean.id)], "text": "사과를 먹어요."}
    )

    assert created.status_code == 201, created.text
    assert "Learner level (CEFR): B1" in llm.calls[0].user
    rounds = list(await db_session.scalars(select(PracticeRound)))
    assert [r.language for r in rounds] == ["ko"]
    assert [r["id"] for r in (await auth_client.get(ROUNDS)).json()["items"]] == [
        created.json()["round_id"]
    ]
    await switch_language(db_session, fake_clock, user.id, Language.EN)
    assert (await auth_client.get(ROUNDS)).json()["items"] == []
    detail = await auth_client.get(f"{ROUNDS}/{created.json()['round_id']}")
    assert detail.status_code == 200


async def test_resubmit_after_switch_uses_the_rounds_language(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    fake_clock: FakeClock,
    user: User,
    llm: FakeLLMProvider,
) -> None:
    await _term(db_session, user, "give up", **_REVIEWED)
    korean = await _term(db_session, user, "사과", Language.KO, **_REVIEWED)
    await db_session.execute(
        update(UserLanguage)
        .where(UserLanguage.user_id == user.id, UserLanguage.language == "en")
        .values(cefr_level="C1")
    )
    await _go_korean(db_session, fake_clock, user)
    evaluation = {
        "terms": [{"term": 1, "verdict": "good", "sense_used": "maçã"}],
        "corrections": [],
        "suggested_text": "사과를 먹어요.",
        "naturalness": "natural",
        "comment_pt": "Ótimo.",
    }
    for _ in range(2):
        llm.add(fake_result(json.dumps(evaluation)))
    first = await auth_client.post(
        ATTEMPTS, json={"term_ids": [str(korean.id)], "text": "사과를 먹어요."}
    )
    await switch_language(db_session, fake_clock, user.id, Language.EN)

    second = await auth_client.post(
        ATTEMPTS, json={"round_id": first.json()["round_id"], "text": "사과가 좋아요."}
    )

    assert second.status_code == 201, second.text
    assert second.json()["round_id"] == first.json()["round_id"]
    assert "Learner level (CEFR): B1" in llm.calls[1].user
    rounds = list(await db_session.scalars(select(PracticeRound)))
    assert [r.language for r in rounds] == ["ko"]
