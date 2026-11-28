from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import User
from tests.factories import make_term

TERMS = "/api/v1/terms"
T0 = datetime(2026, 1, 1, 12, tzinfo=UTC)


def _day(n: int) -> datetime:
    return T0 + timedelta(days=n)


async def _texts(client: AsyncClient, **params: Any) -> list[str]:
    response = await client.get(TERMS, params=params)
    assert response.status_code == 200
    return [item["text"] for item in response.json()["items"]]


async def test_list_returns_fields_and_total(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await make_term(
        db_session, user, "give up", created_at=_day(0), occurrences=[_day(1), _day(3)]
    )

    response = await auth_client.get(TERMS)

    assert response.status_code == 200
    assert response.json() == {
        "items": [
            {
                "id": str(term.id),
                "text": "give up",
                "occurrence_count": 2,
                "created_at": "2026-01-01T12:00:00Z",
                "last_seen_at": "2026-01-04T12:00:00Z",
            }
        ],
        "total": 1,
    }


async def test_list_empty(auth_client: AsyncClient) -> None:
    response = await auth_client.get(TERMS)

    assert response.json() == {"items": [], "total": 0}


async def test_list_paginates(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    for i in range(5):
        await make_term(db_session, user, f"term {i}", created_at=_day(i))

    first = (await auth_client.get(TERMS, params={"limit": 2})).json()
    last = (await auth_client.get(TERMS, params={"limit": 2, "offset": 4})).json()
    beyond = (await auth_client.get(TERMS, params={"limit": 2, "offset": 10})).json()

    assert [i["text"] for i in first["items"]] == ["term 4", "term 3"]
    assert [i["text"] for i in last["items"]] == ["term 0"]
    assert beyond["items"] == []
    assert first["total"] == last["total"] == beyond["total"] == 5


async def test_search_matches_text_notes_and_context_case_insensitively(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    await make_term(db_session, user, "Give Up", created_at=_day(0))
    await make_term(db_session, user, "quit", notes="like GIVE UP", created_at=_day(1))
    await make_term(
        db_session,
        user,
        "surrender",
        occurrences=1,
        context_sentence="They would never give up.",
        created_at=_day(2),
    )
    await make_term(db_session, user, "unrelated", created_at=_day(3))

    response = await auth_client.get(TERMS, params={"q": "  give up "})

    assert [i["text"] for i in response.json()["items"]] == ["surrender", "quit", "Give Up"]
    assert response.json()["total"] == 3


async def test_search_lists_term_once_when_many_occurrences_match(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    await make_term(db_session, user, "run", occurrences=3, context_sentence="run fast")

    response = await auth_client.get(TERMS, params={"q": "fast"})

    assert response.json()["total"] == 1
    [item] = response.json()["items"]
    assert item["occurrence_count"] == 3


async def test_search_treats_wildcards_literally(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    await make_term(db_session, user, "100% sure", created_at=_day(0))
    await make_term(db_session, user, "1000 sure", created_at=_day(1))
    await make_term(db_session, user, "snake_case", created_at=_day(2))
    await make_term(db_session, user, "snakeXcase", created_at=_day(3))
    await make_term(db_session, user, r"back\slash", created_at=_day(4))

    assert await _texts(auth_client, q="0%") == ["100% sure"]
    assert await _texts(auth_client, q="e_c") == ["snake_case"]
    assert await _texts(auth_client, q="\\") == [r"back\slash"]


@pytest.mark.parametrize(("stored", "query"), [("don't", "don\u2019t"), ("don\u2019t", "don't")])
async def test_search_unifies_typographic_quotes(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, stored: str, query: str
) -> None:
    await make_term(db_session, user, stored)

    assert await _texts(auth_client, q=query) == [stored]


async def _sorting_scenario(db: AsyncSession, user: User) -> None:
    # recent:      banana(d2) > apple(d1) > cherry(d0)
    # last_seen:   cherry(d5) > banana(d2, sem ocorrências) > apple(d1)
    # occurrences: cherry(3) > apple(1) > banana(0)
    await make_term(db, user, "cherry", created_at=_day(0), occurrences=[_day(3), _day(5), _day(4)])
    await make_term(db, user, "Apple", created_at=_day(1), occurrences=[_day(1)])
    await make_term(db, user, "banana", created_at=_day(2))


@pytest.mark.parametrize(
    ("sort", "expected"),
    [
        ("recent", ["banana", "Apple", "cherry"]),
        ("last_seen", ["cherry", "banana", "Apple"]),
        ("alpha", ["Apple", "banana", "cherry"]),
        ("occurrences", ["cherry", "Apple", "banana"]),
    ],
)
async def test_sorting(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    sort: str,
    expected: list[str],
) -> None:
    await _sorting_scenario(db_session, user)

    assert await _texts(auth_client, sort=sort) == expected


async def test_default_sort_is_recent(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    await _sorting_scenario(db_session, user)

    assert await _texts(auth_client) == ["banana", "Apple", "cherry"]


async def test_ties_break_stably_across_pages(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    for i in range(4):
        await make_term(db_session, user, f"same {i}", created_at=_day(0))

    pages = [
        await _texts(auth_client, sort="occurrences", limit=2, offset=offset) for offset in (0, 2)
    ]

    # Desempate por id decrescente (UUIDv7: o mais novo primeiro).
    assert pages[0] + pages[1] == [f"same {i}" for i in (3, 2, 1, 0)]


async def test_search_combined_with_sort(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    await make_term(db_session, user, "look up", created_at=_day(0), occurrences=2)
    await make_term(db_session, user, "look after", created_at=_day(1))
    await make_term(db_session, user, "give up", created_at=_day(2), occurrences=3)

    assert await _texts(auth_client, q="look", sort="occurrences") == ["look up", "look after"]
    assert await _texts(auth_client, q="up", sort="alpha") == ["give up", "look up"]


async def test_list_never_shows_other_users_terms(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, other_user: User
) -> None:
    await make_term(db_session, other_user, "give up", occurrences=1, context_sentence="give up")
    await make_term(db_session, user, "mine")

    response = await auth_client.get(TERMS, params={"q": ""})
    searched = await auth_client.get(TERMS, params={"q": "give"})

    assert [i["text"] for i in response.json()["items"]] == ["mine"]
    assert response.json()["total"] == 1
    assert searched.json() == {"items": [], "total": 0}


@pytest.mark.parametrize(
    "params",
    [
        {"sort": "popular"},
        {"limit": 0},
        {"limit": 101},
        {"offset": -1},
        {"q": "x" * 201},
    ],
)
async def test_list_rejects_invalid_params(
    auth_client: AsyncClient, params: dict[str, Any]
) -> None:
    response = await auth_client.get(TERMS, params=params)

    assert response.status_code == 422


async def test_list_requires_session(client: AsyncClient) -> None:
    response = await client.get(TERMS)

    assert response.status_code == 401
