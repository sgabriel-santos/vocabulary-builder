import uuid
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Occurrence, Term, User
from app.domain.terms import CONTEXT_MAX, URL_MAX
from tests.factories import DEFAULT_CREATED_AT, make_term

TERMS = "/api/v1/terms"


def _url(term_id: uuid.UUID, occurrence_id: uuid.UUID) -> str:
    return f"{TERMS}/{term_id}/occurrences/{occurrence_id}"


async def _term_with_occurrence(
    db: AsyncSession, user: User, text: str = "give up"
) -> tuple[Term, Occurrence]:
    term = await make_term(db, user, f"  {text} ", occurrences=1, context_sentence="old")
    occurrence = await db.scalar(select(Occurrence).where(Occurrence.term_id == term.id))
    assert occurrence is not None
    return term, occurrence


async def _stored(db: AsyncSession, occurrence_id: uuid.UUID) -> Occurrence | None:
    return await db.scalar(
        select(Occurrence)
        .where(Occurrence.id == occurrence_id)
        .execution_options(populate_existing=True)
    )


async def test_edit_replaces_fields_and_keeps_original_text_and_capture_date(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term, occurrence = await _term_with_occurrence(db_session, user)

    response = await auth_client.put(
        _url(term.id, occurrence.id),
        json={
            "context_sentence": "  Don't give up.  ",
            "source_url": "https://example.com/a",
            "source_timestamp": "1:02:03",
        },
    )

    assert response.status_code == 200
    assert response.json() == {
        "id": str(occurrence.id),
        "original_text": "give up",
        "context_sentence": "Don't give up.",
        "source_url": "https://example.com/a",
        "source_timestamp_seconds": 3723,
        "captured_at": "2025-12-01T12:00:00Z",
        "sense_index": None,
        "context_audio": None,
        "context_translation": None,
        "source_text_pt": None,
        "source_distinction_pt": None,
    }
    stored = await _stored(db_session, occurrence.id)
    assert stored is not None
    assert (stored.original_text, stored.captured_at) == ("give up", DEFAULT_CREATED_AT)
    assert stored.source_timestamp_seconds == 3723


@pytest.mark.parametrize("payload", [{}, {"context_sentence": None, "source_url": ""}])
async def test_edit_clears_omitted_or_empty_fields(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, payload: dict[str, Any]
) -> None:
    term, occurrence = await _term_with_occurrence(db_session, user)
    await auth_client.put(
        _url(term.id, occurrence.id),
        json={"context_sentence": "x", "source_url": "https://e.com", "source_timestamp": "5"},
    )

    response = await auth_client.put(_url(term.id, occurrence.id), json=payload)

    assert response.status_code == 200
    body = response.json()
    assert (body["context_sentence"], body["source_url"]) == (None, None)
    assert body["source_timestamp_seconds"] is None


@pytest.mark.parametrize(
    ("source_timestamp", "expected"),
    [(None, 222), ("", 222), ("0:10", 10)],
)
async def test_edit_takes_timestamp_from_youtube_url_unless_explicit(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    source_timestamp: str | None,
    expected: int,
) -> None:
    term, occurrence = await _term_with_occurrence(db_session, user)

    response = await auth_client.put(
        _url(term.id, occurrence.id),
        json={
            "source_url": "https://www.youtube.com/watch?v=abc&t=3m42s",
            "source_timestamp": source_timestamp,
        },
    )

    assert response.status_code == 200
    assert response.json()["source_timestamp_seconds"] == expected


@pytest.mark.parametrize(
    ("payload", "detail"),
    [
        (
            {"context_sentence": "a" * (CONTEXT_MAX + 1)},
            {"code": "too_long", "field": "context_sentence", "max": CONTEXT_MAX},
        ),
        (
            {"source_url": "https://e.com/" + "a" * URL_MAX},
            {"code": "too_long", "field": "source_url", "max": URL_MAX},
        ),
        ({"source_url": "ftp://e.com"}, {"code": "invalid_url", "field": "source_url"}),
        ({"source_timestamp": "1:75"}, {"code": "invalid_timestamp", "field": "source_timestamp"}),
    ],
)
async def test_edit_validation_errors_change_nothing(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    payload: dict[str, Any],
    detail: dict[str, Any],
) -> None:
    term, occurrence = await _term_with_occurrence(db_session, user)

    response = await auth_client.put(_url(term.id, occurrence.id), json=payload)

    assert response.status_code == 422
    assert response.json() == {"detail": detail}
    stored = await _stored(db_session, occurrence.id)
    assert stored is not None
    assert stored.context_sentence == "old"


async def test_delete_last_occurrence_keeps_term(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term, occurrence = await _term_with_occurrence(db_session, user)

    response = await auth_client.delete(_url(term.id, occurrence.id))

    assert response.status_code == 204
    assert await _stored(db_session, occurrence.id) is None
    detail = await auth_client.get(f"{TERMS}/{term.id}")
    assert detail.status_code == 200
    assert detail.json()["occurrences"] == []


async def test_delete_removes_only_that_occurrence(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await make_term(db_session, user, "give up", occurrences=2)
    first, second = await db_session.scalars(
        select(Occurrence).where(Occurrence.term_id == term.id).order_by(Occurrence.id)
    )

    response = await auth_client.delete(_url(term.id, first.id))

    assert response.status_code == 204
    detail = (await auth_client.get(f"{TERMS}/{term.id}")).json()
    assert [o["id"] for o in detail["occurrences"]] == [str(second.id)]


@pytest.mark.parametrize(
    ("method", "payload"), [("PUT", {"context_sentence": "hijack"}), ("DELETE", None)]
)
async def test_occurrence_of_another_term_is_not_found(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    method: str,
    payload: dict[str, Any] | None,
) -> None:
    term, _ = await _term_with_occurrence(db_session, user, "mine")
    _, foreign_occurrence = await _term_with_occurrence(db_session, user, "other")

    response = await auth_client.request(method, _url(term.id, foreign_occurrence.id), json=payload)

    assert response.status_code == 404
    assert response.json() == {"detail": {"code": "occurrence_not_found"}}
    stored = await _stored(db_session, foreign_occurrence.id)
    assert stored is not None
    assert stored.context_sentence == "old"


@pytest.mark.parametrize(
    ("method", "payload"), [("PUT", {"context_sentence": "hijack"}), ("DELETE", None)]
)
async def test_missing_occurrence_is_not_found(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    method: str,
    payload: dict[str, Any] | None,
) -> None:
    term, _ = await _term_with_occurrence(db_session, user)

    response = await auth_client.request(method, _url(term.id, uuid.uuid7()), json=payload)

    assert response.status_code == 404
    assert response.json() == {"detail": {"code": "occurrence_not_found"}}


@pytest.mark.parametrize(
    ("method", "payload"), [("PUT", {"context_sentence": "hijack"}), ("DELETE", None)]
)
async def test_occurrence_of_other_users_term_is_not_found(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    other_user: User,
    method: str,
    payload: dict[str, Any] | None,
) -> None:
    term, occurrence = await _term_with_occurrence(db_session, other_user)

    response = await auth_client.request(method, _url(term.id, occurrence.id), json=payload)

    assert response.status_code == 404
    assert response.json() == {"detail": {"code": "term_not_found"}}
    stored = await _stored(db_session, occurrence.id)
    assert stored is not None
    assert stored.context_sentence == "old"


async def test_occurrence_edit_requires_session(client: AsyncClient) -> None:
    response = await client.put(_url(uuid.uuid7(), uuid.uuid7()), json={})

    assert response.status_code == 401
