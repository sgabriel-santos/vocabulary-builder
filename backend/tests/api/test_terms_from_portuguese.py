"""`POST /terms/from-portuguese` (blueprint F-24 §4.2)."""

from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Occurrence, Term, User
from app.domain.languages import Language
from app.domain.terms import TermStatus
from tests.factories import (
    make_call_log,
    make_term,
    make_user_language,
    set_daily_limit,
)
from tests.fakes.clock import FakeClock

URL = "/api/v1/terms/from-portuguese"
BODY = {
    "language": "en",
    "term": " Sleeve ",
    "source_text": "  manga  ",
    "distinction": " A parte da roupa ",
}


async def _terms(db: AsyncSession, user: User) -> list[Term]:
    rows = await db.scalars(
        select(Term).where(Term.user_id == user.id).execution_options(populate_existing=True)
    )
    return list(rows)


async def _occurrences(db: AsyncSession, term: Term) -> list[Occurrence]:
    rows = await db.scalars(select(Occurrence).where(Occurrence.term_id == term.id))
    return list(rows)


async def test_creates_the_term_and_the_occurrence(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    response = await auth_client.post(URL, json=BODY)

    assert response.status_code == 200, response.text
    [term] = await _terms(db_session, user)
    assert response.json() == {
        "created": True,
        "term": {"id": str(term.id), "text": "Sleeve"},
        "language": "en",
        "active_language": "en",
    }
    assert (term.normalized_text, term.status, term.queued_at, term.notes) == (
        "sleeve",
        TermStatus.PENDING,
        fake_clock.now(),
        None,
    )
    [occurrence] = await _occurrences(db_session, term)
    assert (occurrence.original_text, occurrence.context_sentence, occurrence.source_url) == (
        "Sleeve",
        None,
        None,
    )
    assert (occurrence.source_text_pt, occurrence.source_distinction_pt) == (
        "manga",
        "A parte da roupa",
    )


@pytest.mark.parametrize("distinction", [None, "   "])
async def test_distinction_is_optional(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, distinction: str | None
) -> None:
    response = await auth_client.post(URL, json=BODY | {"distinction": distinction})

    assert response.status_code == 200, response.text
    [term] = await _terms(db_session, user)
    [occurrence] = await _occurrences(db_session, term)
    assert occurrence.source_distinction_pt is None


async def test_existing_term_is_left_untouched(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await make_term(db_session, user, "sleeve", occurrences=1, notes="mine")
    term.status = TermStatus.READY
    await db_session.flush()
    await db_session.refresh(term)
    queued_at, updated_at = term.queued_at, term.updated_at

    response = await auth_client.post(URL, json=BODY)

    assert response.status_code == 200, response.text
    assert response.json() == {
        "created": False,
        "term": {"id": str(term.id), "text": "sleeve"},
        "language": "en",
        "active_language": "en",
    }
    [stored] = await _terms(db_session, user)
    assert (stored.status, stored.queued_at, stored.updated_at, stored.notes) == (
        TermStatus.READY,
        queued_at,
        updated_at,
        "mine",
    )
    [occurrence] = await _occurrences(db_session, stored)
    assert occurrence.source_text_pt is None


async def test_repeated_save_reports_the_term_as_existing(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    first = await auth_client.post(URL, json=BODY)
    second = await auth_client.post(URL, json=BODY)

    assert second.status_code == 200, second.text
    assert (second.json()["created"], second.json()["term"]) == (False, first.json()["term"])
    [term] = await _terms(db_session, user)
    assert len(await _occurrences(db_session, term)) == 1


async def test_saves_in_the_language_of_the_search(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    await make_user_language(db_session, user, language=Language.KO, active=False)

    response = await auth_client.post(URL, json=BODY | {"language": "ko", "term": "소매"})

    assert response.status_code == 200, response.text
    assert (response.json()["language"], response.json()["active_language"]) == ("ko", "en")
    [term] = await _terms(db_session, user)
    assert term.language == "ko"


async def test_works_with_the_ai_limit_reached(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    await set_daily_limit(db_session, user, "0.10")
    await make_call_log(db_session, user, "0.20", fake_clock.now())

    response = await auth_client.post(URL, json=BODY)

    assert response.status_code == 200, response.text
    assert response.json()["created"] is True


@pytest.mark.parametrize(
    ("overrides", "detail"),
    [
        ({"term": "  "}, {"code": "term_required", "field": "term"}),
        ({"term": "?!"}, {"code": "term_no_alnum", "field": "term"}),
        ({"term": "a" * 201}, {"code": "too_long", "field": "term", "max": 200}),
        ({"source_text": " "}, {"code": "source_text_invalid"}),
        ({"source_text": "a" * 101}, {"code": "source_text_invalid"}),
        ({"distinction": "a" * 61}, {"code": "too_long", "field": "distinction", "max": 60}),
        ({"language": "ko"}, {"code": "language_not_studied"}),
    ],
)
async def test_invalid_request(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    overrides: dict[str, Any],
    detail: dict[str, Any],
) -> None:
    response = await auth_client.post(URL, json=BODY | overrides)

    assert response.status_code == 422
    assert response.json()["detail"] == detail
    assert await _terms(db_session, user) == []


async def test_requires_a_session(client: AsyncClient) -> None:
    response = await client.post(URL, json=BODY)

    assert response.status_code == 401
