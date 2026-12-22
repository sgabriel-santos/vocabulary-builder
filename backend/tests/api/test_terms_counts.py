"""Contagens por estado, busca pela tradução e próxima revisão (RF-014 a RF-016, RN-007)."""

from datetime import timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Term, User
from app.domain.languages import Language
from app.domain.review import Phase
from app.domain.terms import TermStatus
from tests.factories import make_card, make_enrichment, make_term, make_user_language
from tests.fakes.clock import FakeClock

TERMS = "/api/v1/terms"
COUNTS = "/api/v1/terms/counts"

_MASTERY = ("new", "learning", "review", "mastered", "leech", "suspended")
_STATUS = ("processing", "failed", "unrecognized", "merge_pending")

_SEEN: dict[str, Any] = {"step": None, "difficulty": 5.0, "reps": 3}
_REVIEW: dict[str, Any] = {**_SEEN, "phase": Phase.REVIEW, "stability": 5.0}


async def _term(
    db: AsyncSession,
    user: User,
    text: str,
    status: TermStatus = TermStatus.READY,
    language: Language = Language.EN,
    **card: Any,
) -> Term:
    term = await make_term(db, user, text, language=language)
    term.status = status
    if card:
        await make_card(db, term, **card)
    await db.flush()
    return term


async def _every_state(db: AsyncSession, user: User) -> None:
    target = await _term(db, user, "new one", phase=Phase.LEARNING, reps=0)
    await _term(db, user, "learning one", **_SEEN, phase=Phase.LEARNING, stability=1.0)
    await _term(db, user, "relearning one", **_SEEN, phase=Phase.RELEARNING, stability=90.0)
    await _term(db, user, "review one", **_REVIEW)
    await _term(db, user, "mastered one", **_SEEN, phase=Phase.REVIEW, stability=90.0)
    await _term(db, user, "leech one", **_REVIEW, lapses=8)
    await _term(db, user, "suspended new", suspended=True, phase=Phase.LEARNING, reps=0)
    await _term(db, user, "suspended review", **_REVIEW, suspended=True)
    await _term(db, user, "pending one", TermStatus.PENDING)
    await _term(db, user, "enriching one", TermStatus.ENRICHING)
    await _term(db, user, "failed one", TermStatus.FAILED)
    await _term(db, user, "failed with card", TermStatus.FAILED, **_REVIEW)
    await _term(db, user, "unrecognized one", TermStatus.UNRECOGNIZED)
    await _term(db, user, "ready without card")
    duplicate = await _term(db, user, "duplicate one", TermStatus.PENDING)
    duplicate.merge_target_id = target.id
    await make_user_language(db, user, Language.KO, active=False)
    await _term(db, user, "\ud3ec\uae30\ud558\ub2e4", language=Language.KO, **_REVIEW)
    await db.flush()


async def test_each_count_equals_the_total_of_the_filtered_list(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    await _every_state(db_session, user)

    response = await auth_client.get(COUNTS)

    assert response.status_code == 200, response.text
    counts = response.json()
    filters = [("mastery", name) for name in _MASTERY] + [("status", name) for name in _STATUS]
    for param, name in filters:
        listed = (await auth_client.get(TERMS, params={param: name})).json()
        assert counts[name] == listed["total"], name
        assert counts[name] > 0, name
    assert counts["total"] == (await auth_client.get(TERMS)).json()["total"] == 15
    assert set(counts) == {"total", *_MASTERY, *_STATUS}


async def test_counts_ignore_search_and_filters(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    await _every_state(db_session, user)

    plain = await auth_client.get(COUNTS)
    filtered = await auth_client.get(COUNTS, params={"q": "leech", "mastery": "new"})

    assert filtered.json() == plain.json()


async def test_counts_without_terms_are_zero(auth_client: AsyncClient) -> None:
    response = await auth_client.get(COUNTS)

    assert response.status_code == 200
    assert set(response.json().values()) == {0}


async def test_counts_requires_session(client: AsyncClient) -> None:
    assert (await client.get(COUNTS)).status_code == 401


async def _texts(client: AsyncClient, q: str) -> list[str]:
    response = await client.get(TERMS, params={"q": q})
    assert response.status_code == 200, response.text
    return [item["text"] for item in response.json()["items"]]


def _sense(translation: str) -> dict[str, Any]:
    return {
        "part_of_speech": "verb",
        "definition": "a definition",
        "definition_pt": "definição",
        "translation_pt": translation,
        "is_common": True,
    }


async def test_search_finds_only_the_main_translation(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _term(db_session, user, "give up")
    await make_enrichment(db_session, term, senses=[_sense("desistir"), _sense("entregar")])
    await _term(db_session, user, "no enrichment")

    assert await _texts(auth_client, "DESIST") == ["give up"]
    assert await _texts(auth_client, "entregar") == []
    assert await _texts(auth_client, "no enrich") == ["no enrichment"]


@pytest.mark.parametrize("q", ["d'água", "d\u2019água"])
async def test_search_unifies_quotes_in_the_translation(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, q: str
) -> None:
    term = await _term(db_session, user, "waterfall")
    await make_enrichment(db_session, term, senses=[_sense("queda d\u2019água")])

    assert await _texts(auth_client, q) == ["waterfall"]


@pytest.mark.parametrize(("q", "expected"), [("100%", ["literal"]), ("a_b", [])])
async def test_search_escapes_wildcards_in_the_translation(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    q: str,
    expected: list[str],
) -> None:
    literal = await _term(db_session, user, "literal")
    await make_enrichment(db_session, literal, senses=[_sense("100% certo")])
    other = await _term(db_session, user, "other")
    await make_enrichment(db_session, other, senses=[_sense("1000 vezes axb")])

    assert await _texts(auth_client, q) == expected


@pytest.mark.parametrize(
    ("card", "expected"),
    [
        ({"reps": 0, "phase": Phase.LEARNING}, None),
        ({**_REVIEW, "days": 0}, 0),
        ({**_REVIEW, "days": 3}, 3),
        ({**_REVIEW, "days": -2}, -2),
    ],
)
async def test_list_returns_days_until_the_next_review(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    fake_clock: FakeClock,
    card: dict[str, Any],
    expected: int | None,
) -> None:
    fields = dict(card)
    fields["due_at"] = fake_clock.now() + timedelta(days=fields.pop("days", 0))
    await _term(db_session, user, "give up", **fields)

    response = await auth_client.get(TERMS)

    assert response.json()["items"][0]["review"]["due_in_days"] == expected
