import uuid
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Occurrence, Term, User
from app.domain.terms import CONTEXT_MAX, NOTES_MAX, TERM_MAX, URL_MAX, TermOrigin
from tests.factories import make_term
from tests.fakes.clock import FakeClock

TERMS = "/api/v1/terms"


async def _term(db: AsyncSession, term_id: str) -> Term:
    term = await db.scalar(
        select(Term).where(Term.id == uuid.UUID(term_id)).execution_options(populate_existing=True)
    )
    assert term is not None
    return term


async def _occurrences(db: AsyncSession, term_id: str | uuid.UUID) -> list[Occurrence]:
    rows = await db.scalars(
        select(Occurrence)
        .where(Occurrence.term_id == uuid.UUID(str(term_id)))
        .order_by(Occurrence.id)
    )
    return list(rows)


async def _count(db: AsyncSession, model: type[Term] | type[Occurrence]) -> int:
    return await db.scalar(select(func.count()).select_from(model)) or 0


async def test_capture_new_term(
    auth_client: AsyncClient, db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    response = await auth_client.post(
        TERMS,
        json={
            "term": "  Give   Up! ",
            "context_sentence": "Never give up.",
            "source_url": "https://example.com/article",
            "source_timestamp": "1:02",
            "notes": "desistir",
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["created"] is True
    assert body["term"]["text"] == "Give Up!"

    term = await _term(db_session, body["term"]["id"])
    assert (term.normalized_text, term.notes) == ("give up", "desistir")
    assert (term.status, term.origin, term.term_type) == ("pending", "manual", None)
    assert term.created_at == fake_clock.now()

    [occurrence] = await _occurrences(db_session, term.id)
    assert str(occurrence.id) == body["occurrence_id"]
    assert occurrence.original_text == "Give   Up!"
    assert occurrence.context_sentence == "Never give up."
    assert occurrence.source_url == "https://example.com/article"
    assert occurrence.source_timestamp_seconds == 62
    assert occurrence.captured_at == fake_clock.now()


async def test_capture_only_term_leaves_optionals_empty(
    auth_client: AsyncClient, db_session: AsyncSession
) -> None:
    response = await auth_client.post(
        TERMS,
        json={"term": "word", "context_sentence": "  ", "source_url": "", "notes": " "},
    )

    assert response.status_code == 201
    term = await _term(db_session, response.json()["term"]["id"])
    assert term.notes is None
    [occurrence] = await _occurrences(db_session, term.id)
    assert occurrence.context_sentence is None
    assert occurrence.source_url is None
    assert occurrence.source_timestamp_seconds is None


async def test_recapture_variations_add_occurrences_to_same_term(
    auth_client: AsyncClient, db_session: AsyncSession
) -> None:
    first = (await auth_client.post(TERMS, json={"term": "give up"})).json()
    second = await auth_client.post(TERMS, json={"term": "Give Up!"})
    third = await auth_client.post(TERMS, json={"term": "to give up"})

    for response in (second, third):
        assert response.status_code == 201
        assert response.json()["created"] is False
        assert response.json()["term"] == first["term"]

    term = await _term(db_session, first["term"]["id"])
    assert term.text == "give up"
    occurrences = await _occurrences(db_session, term.id)
    assert [o.original_text for o in occurrences] == ["give up", "Give Up!", "to give up"]
    assert await _count(db_session, Term) == 1


async def test_recapture_keeps_origin(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    existing = await make_term(db_session, user, "give up", origin=TermOrigin.BULK_IMPORT)

    response = await auth_client.post(TERMS, json={"term": "give up"})

    assert response.json()["created"] is False
    term = await _term(db_session, str(existing.id))
    assert term.origin == "bulk_import"


async def test_recapture_appends_notes(auth_client: AsyncClient, db_session: AsyncSession) -> None:
    first = (await auth_client.post(TERMS, json={"term": "give up"})).json()
    await auth_client.post(TERMS, json={"term": "give up", "notes": "first"})
    await auth_client.post(TERMS, json={"term": "give up"})
    await auth_client.post(TERMS, json={"term": "give up", "notes": "second"})

    term = await _term(db_session, first["term"]["id"])
    assert term.notes == "first\n\nsecond"


async def test_recapture_notes_overflow_saves_nothing(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    existing = await make_term(
        db_session, user, "give up", notes="x" * (NOTES_MAX - 2), occurrences=1
    )
    # Fecha o savepoint do cenário: o rollback do caso de uso não pode desfazê-lo.
    await db_session.commit()
    term_id = existing.id  # o rollback do caso de uso expira os objetos da sessão

    response = await auth_client.post(
        TERMS, json={"term": "give up", "notes": "y", "context_sentence": "ctx"}
    )

    assert response.status_code == 422
    assert response.json() == {
        "detail": {"code": "notes_overflow", "field": "notes", "max": NOTES_MAX}
    }
    term = await _term(db_session, str(term_id))
    assert term.notes == "x" * (NOTES_MAX - 2)
    assert len(await _occurrences(db_session, term_id)) == 1


async def test_youtube_url_fills_timestamp(
    auth_client: AsyncClient, db_session: AsyncSession
) -> None:
    response = await auth_client.post(
        TERMS, json={"term": "word", "source_url": "https://youtu.be/abc?t=3m42s"}
    )
    explicit = await auth_client.post(
        TERMS,
        json={
            "term": "word",
            "source_url": "https://youtu.be/abc?t=3m42s",
            "source_timestamp": "10",
        },
    )

    occurrences = await _occurrences(db_session, response.json()["term"]["id"])
    by_id = {str(o.id): o.source_timestamp_seconds for o in occurrences}
    assert by_id[response.json()["occurrence_id"]] == 222
    assert by_id[explicit.json()["occurrence_id"]] == 10


@pytest.mark.parametrize(
    ("payload", "detail"),
    [
        ({"term": "   "}, {"code": "term_required", "field": "term"}),
        ({"term": "!!!"}, {"code": "term_no_alnum", "field": "term"}),
        ({"term": "a" * (TERM_MAX + 1)}, {"code": "too_long", "field": "term", "max": TERM_MAX}),
        (
            {"term": "a", "context_sentence": "x" * (CONTEXT_MAX + 1)},
            {"code": "too_long", "field": "context_sentence", "max": CONTEXT_MAX},
        ),
        (
            {"term": "a", "source_url": "https://e.com/" + "x" * URL_MAX},
            {"code": "too_long", "field": "source_url", "max": URL_MAX},
        ),
        (
            {"term": "a", "notes": "x" * (NOTES_MAX + 1)},
            {"code": "too_long", "field": "notes", "max": NOTES_MAX},
        ),
        (
            {"term": "a", "source_url": "ftp://e.com"},
            {"code": "invalid_url", "field": "source_url"},
        ),
        (
            {"term": "a", "source_timestamp": "1:75"},
            {"code": "invalid_timestamp", "field": "source_timestamp"},
        ),
    ],
)
async def test_capture_validation_errors(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    payload: dict[str, Any],
    detail: dict[str, Any],
) -> None:
    response = await auth_client.post(TERMS, json=payload)

    assert response.status_code == 422
    assert response.json() == {"detail": detail}
    assert await _count(db_session, Term) == 0


async def test_capture_above_safety_limit_is_generic_422(auth_client: AsyncClient) -> None:
    response = await auth_client.post(TERMS, json={"term": "a" * 10_001})

    assert response.status_code == 422
    assert isinstance(response.json()["detail"], list)


async def test_capture_does_not_reuse_other_users_term(
    auth_client: AsyncClient, db_session: AsyncSession, other_user: User
) -> None:
    theirs = await make_term(db_session, other_user, "give up", occurrences=1)

    response = await auth_client.post(TERMS, json={"term": "give up"})

    assert response.json()["created"] is True
    assert response.json()["term"]["id"] != str(theirs.id)
    assert len(await _occurrences(db_session, theirs.id)) == 1


async def test_capture_requires_session(client: AsyncClient) -> None:
    response = await client.post(TERMS, json={"term": "word"})

    assert response.status_code == 401


async def test_capture_requires_origin(auth_client: AsyncClient) -> None:
    response = await auth_client.post(TERMS, json={"term": "word"}, headers={"Origin": ""})

    assert response.status_code == 403
