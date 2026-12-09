"""`POST /practice/draws` (RF-003, RF-004, RF-006, RN-001 a RN-003, RN-007)."""

import random
import uuid
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import (
    PracticeAttempt,
    PracticeRound,
    PracticeRoundTerm,
    Term,
    User,
)
from app.core.container import get_random
from app.domain.review import Phase
from tests.factories import make_card, make_enrichment, make_term

DRAWS = "/api/v1/practice/draws"
_REVIEWED: dict[str, Any] = {
    "phase": Phase.REVIEW,
    "step": None,
    "stability": 5.0,
    "difficulty": 5.0,
    "reps": 3,
}


@pytest.fixture(autouse=True)
def _seeded_random(app: FastAPI) -> None:
    app.dependency_overrides[get_random] = lambda: random.Random(1)  # noqa: S311 - sorteio reproduzível


async def _eligible(db: AsyncSession, user: User, text: str) -> Term:
    term = await make_term(db, user, text)
    await make_card(db, term, **_REVIEWED)
    return term


async def _draw(client: AsyncClient, payload: dict[str, Any]) -> dict[str, Any]:
    response = await client.post(DRAWS, json=payload)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


async def test_requires_session(client: AsyncClient) -> None:
    response = await client.post(DRAWS, json={"count": 3})

    assert response.status_code == 401


@pytest.mark.parametrize("count", [0, 5])
async def test_count_out_of_range_is_rejected(auth_client: AsyncClient, count: int) -> None:
    response = await auth_client.post(DRAWS, json={"count": count})

    assert response.status_code == 422


async def test_draws_distinct_terms_with_senses(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    terms = [await _eligible(db_session, user, f"term {i}") for i in range(5)]
    await make_enrichment(db_session, terms[0])

    body = await _draw(auth_client, {"count": 3})

    ids = [t["id"] for t in body["terms"]]
    assert len(ids) == len(set(ids)) == 3
    assert set(ids) <= {str(t.id) for t in terms}
    assert body["eligible_count"] == 5
    by_id = {t["id"]: t for t in body["terms"]}
    for term in terms:
        drawn = by_id.get(str(term.id))
        if drawn is None:
            continue
        assert drawn["text"] == term.text
        if term is terms[0]:
            assert drawn["senses"][0] == {
                "part_of_speech": "verb",
                "definition_en": "to stop trying",
                "translation_pt": "desistir",
            }
        else:
            assert drawn["senses"] == []


async def test_exclusions_are_respected(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    terms = [await _eligible(db_session, user, f"term {i}") for i in range(4)]
    excluded = [str(t.id) for t in terms[:3]]

    body = await _draw(auth_client, {"count": 1, "exclude_term_ids": excluded})

    assert [t["id"] for t in body["terms"]] == [str(terms[3].id)]
    assert body["eligible_count"] == 4


async def test_fewer_eligible_than_requested(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    await _eligible(db_session, user, "give up")

    body = await _draw(auth_client, {"count": 4})

    assert len(body["terms"]) == 1
    assert body["eligible_count"] == 1


async def test_no_eligible_terms(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await make_term(db_session, user, "brand new")
    await make_card(db_session, term)

    body = await _draw(auth_client, {"count": 3})

    assert body == {"terms": [], "eligible_count": 0}


async def test_other_users_terms_never_appear(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, other_user: User
) -> None:
    mine = await _eligible(db_session, user, "give up")
    await _eligible(db_session, other_user, "grumpy")

    body = await _draw(auth_client, {"count": 4})

    assert [t["id"] for t in body["terms"]] == [str(mine.id)]
    assert body["eligible_count"] == 1


async def test_too_many_exclusions_are_rejected(auth_client: AsyncClient) -> None:
    payload = {"count": 1, "exclude_term_ids": [str(uuid.uuid4()) for _ in range(5)]}

    response = await auth_client.post(DRAWS, json=payload)

    assert response.status_code == 422


async def test_nothing_is_saved(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    await _eligible(db_session, user, "give up")

    await _draw(auth_client, {"count": 3})

    for model in (PracticeRound, PracticeRoundTerm, PracticeAttempt):
        assert await db_session.scalar(select(func.count()).select_from(model)) == 0
