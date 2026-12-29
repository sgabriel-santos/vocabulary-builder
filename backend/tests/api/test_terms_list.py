from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Term, User, UserSettings
from app.domain.review import Phase
from app.domain.terms import TermStatus
from tests.factories import (
    make_call_log,
    make_card,
    make_enrichment,
    make_service_limits,
    make_term,
    set_daily_limit,
)
from tests.fakes.clock import FakeClock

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
                "status": "pending",
                "term_type": None,
                "main_translation": None,
                "merge_pending": False,
                "review": None,
            }
        ],
        "total": 1,
        "failed_count": 0,
        "ai_block": None,
    }


async def test_list_empty(auth_client: AsyncClient) -> None:
    response = await auth_client.get(TERMS)

    assert response.json() == {
        "items": [],
        "total": 0,
        "failed_count": 0,
        "ai_block": None,
    }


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
    assert (searched.json()["items"], searched.json()["total"]) == ([], 0)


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


# --- enriquecimento na lista (RF-005, RF-013, RF-014, RF-015, RN-014) ---


async def _term_with_status(
    db: AsyncSession, user: User, text: str, status: TermStatus, *, day: int = 0
) -> Term:
    term = await make_term(db, user, text, created_at=_day(day))
    term.status = status
    await db.flush()
    return term


async def _scenario(db: AsyncSession, user: User) -> dict[str, Term]:
    """Um termo por situação; `ready` e `merge` têm enriquecimento."""
    terms = {
        "ready": await _term_with_status(db, user, "give up", TermStatus.READY, day=6),
        "pending": await _term_with_status(db, user, "look after", TermStatus.PENDING, day=5),
        "enriching": await _term_with_status(db, user, "break in", TermStatus.ENRICHING, day=4),
        "failed": await _term_with_status(db, user, "give in", TermStatus.FAILED, day=3),
        "unrecognized": await _term_with_status(db, user, "asdf", TermStatus.UNRECOGNIZED, day=2),
        "merge": await _term_with_status(db, user, "gave up", TermStatus.READY, day=1),
    }
    await make_enrichment(db, terms["ready"])
    await make_enrichment(db, terms["merge"], canonical="give up")
    terms["merge"].merge_target_id = terms["ready"].id
    await db.flush()
    return terms


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        ("all", ["give up", "look after", "break in", "give in", "asdf", "gave up"]),
        ("ready", ["give up", "gave up"]),
        ("processing", ["look after", "break in"]),
        ("failed", ["give in"]),
        ("unrecognized", ["asdf"]),
        ("merge_pending", ["gave up"]),
    ],
)
async def test_list_filters_by_status(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, status: str, expected: list[str]
) -> None:
    await _scenario(db_session, user)

    assert await _texts(auth_client, status=status) == expected


async def test_status_filter_combines_with_search_and_sort(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    await _scenario(db_session, user)

    texts = await _texts(auth_client, status="ready", q="up", sort="alpha")

    assert texts == ["gave up", "give up"]


async def test_merge_proposal_counts_as_pending_in_any_status(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    terms = await _scenario(db_session, user)
    terms["merge"].status = TermStatus.PENDING
    await db_session.flush()

    assert await _texts(auth_client, status="merge_pending") == ["gave up"]


async def test_list_items_show_status_type_translation_and_merge(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    await _scenario(db_session, user)

    items = {i["text"]: i for i in (await auth_client.get(TERMS)).json()["items"]}

    assert items["give up"] | {"id": None, "created_at": None, "last_seen_at": None} == {
        "id": None,
        "text": "give up",
        "occurrence_count": 0,
        "created_at": None,
        "last_seen_at": None,
        "status": "ready",
        "term_type": None,
        "main_translation": "desistir",
        "merge_pending": False,
        "review": None,
    }
    assert (items["look after"]["main_translation"], items["look after"]["term_type"]) == (
        None,
        None,
    )
    assert items["gave up"]["merge_pending"] is True
    assert {i["status"] for i in items.values()} == {
        "ready",
        "pending",
        "enriching",
        "failed",
        "unrecognized",
    }


async def test_list_shows_term_type_copied_by_processing(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    terms = await _scenario(db_session, user)
    terms["ready"].term_type = "phrasal_verb"
    await db_session.flush()

    items = (await auth_client.get(TERMS, params={"status": "ready"})).json()["items"]

    assert {i["text"]: i["term_type"] for i in items} == {
        "give up": "phrasal_verb",
        "gave up": None,
    }


async def test_failed_count_ignores_the_filter(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, other_user: User
) -> None:
    await _scenario(db_session, user)
    await _term_with_status(db_session, other_user, "give in", TermStatus.FAILED)

    for status in ("all", "ready", "unrecognized"):
        body = (await auth_client.get(TERMS, params={"status": status})).json()
        assert body["failed_count"] == 1


@pytest.mark.parametrize(("spent", "block"), [("0.49", None), ("0.50", "daily_limit")])
async def test_ai_block(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    fake_clock: FakeClock,
    spent: str,
    block: str | None,
) -> None:
    await set_daily_limit(db_session, user, "0.50")
    await make_call_log(db_session, user, spent, fake_clock.now())

    body = (await auth_client.get(TERMS)).json()

    assert body["ai_block"] == block


async def test_ai_block_when_the_global_limit_is_reached(
    auth_client: AsyncClient, db_session: AsyncSession
) -> None:
    await make_service_limits(db_session, "0")

    body = (await auth_client.get(TERMS)).json()

    assert body["ai_block"] == "paused"


async def test_invalid_status_filter_is_rejected(auth_client: AsyncClient) -> None:
    response = await auth_client.get(TERMS, params={"status": "done"})

    assert response.status_code == 422


# --- domínio na lista (RF-013, RF-014, RN-013, RN-014) ---


def _reviewed(phase: Phase, stability: float, lapses: int = 0) -> dict[str, Any]:
    return {
        "phase": phase,
        "step": None if phase == Phase.REVIEW else 0,
        "stability": stability,
        "difficulty": 5.0,
        "reps": 4,
        "lapses": lapses,
        "last_review_at": T0,
    }


async def _mastery_scenario(db: AsyncSession, user: User) -> dict[str, Term]:
    """Um termo por estado de domínio; todos `ready` exceto `failed`."""
    specs: list[tuple[str, TermStatus, dict[str, Any] | None]] = [
        ("new one", TermStatus.READY, {}),
        ("learning one", TermStatus.READY, _reviewed(Phase.LEARNING, 0.5)),
        ("review one", TermStatus.READY, _reviewed(Phase.REVIEW, 10.0)),
        ("mastered one", TermStatus.READY, _reviewed(Phase.REVIEW, 70.0)),
        ("leech one", TermStatus.FAILED, _reviewed(Phase.REVIEW, 3.0, lapses=5)),
        ("suspended one", TermStatus.READY, _reviewed(Phase.REVIEW, 70.0) | {"suspended": True}),
        ("no card", TermStatus.PENDING, None),
    ]
    terms = {}
    for day, (text, status, card) in enumerate(specs):
        term = await _term_with_status(db, user, text, status, day=-day)
        if card is not None:
            await make_card(db, term, **card)
        terms[text] = term
    return terms


@pytest.mark.parametrize(
    ("mastery", "expected"),
    [
        ("all", ["new one", "learning one", "review one", "mastered one", "leech one",
                 "suspended one", "no card"]),
        ("new", ["new one"]),
        ("learning", ["learning one"]),
        ("review", ["review one"]),
        ("mastered", ["mastered one"]),
        ("leech", ["leech one"]),
        ("suspended", ["suspended one"]),
        ("no_card", ["no card"]),
    ],
)  # fmt: skip
async def test_list_filters_by_mastery(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    mastery: str,
    expected: list[str],
) -> None:
    await _mastery_scenario(db_session, user)

    assert await _texts(auth_client, mastery=mastery) == expected


async def test_mastery_filter_combines_with_status_and_search(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    await _mastery_scenario(db_session, user)

    assert await _texts(auth_client, mastery="leech", status="ready") == []
    assert await _texts(auth_client, mastery="leech", status="failed") == ["leech one"]
    assert await _texts(auth_client, mastery="review", q="one", sort="alpha") == ["review one"]
    assert await _texts(auth_client, mastery="no_card", q="one") == []


async def test_list_items_show_mastery_and_strength(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    await _mastery_scenario(db_session, user)

    items = {i["text"]: i["review"] for i in (await auth_client.get(TERMS)).json()["items"]}

    assert items == {
        "new one": {"mastery": "new", "strength": 0, "suspended": False, "due_in_days": None},
        "learning one": {
            "mastery": "learning",
            "strength": 1,
            "suspended": False,
            "due_in_days": -31,
        },
        "review one": {"mastery": "review", "strength": 3, "suspended": False, "due_in_days": -31},
        "mastered one": {
            "mastery": "mastered",
            "strength": 5,
            "suspended": False,
            "due_in_days": -31,
        },
        "leech one": {"mastery": "leech", "strength": 2, "suspended": False, "due_in_days": -31},
        "suspended one": {
            "mastery": "mastered",
            "strength": 5,
            "suspended": True,
            "due_in_days": -31,
        },
        "no card": None,
    }


async def test_mastered_threshold_reclassifies_filter_and_bars(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    await _mastery_scenario(db_session, user)
    db_session.add(UserSettings(user_id=user.id, mastered_stability_days=300))
    await db_session.flush()

    assert await _texts(auth_client, mastery="mastered") == []
    items = {i["text"]: i["review"] for i in (await auth_client.get(TERMS)).json()["items"]}
    assert items["mastered one"] == {
        "mastery": "review",
        "strength": 3,
        "suspended": False,
        "due_in_days": -31,
    }


async def test_mastery_filter_never_mixes_users(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, other_user: User
) -> None:
    await _mastery_scenario(db_session, user)
    foreign = await _term_with_status(db_session, other_user, "foreign", TermStatus.READY)
    await make_card(db_session, foreign)

    assert await _texts(auth_client, mastery="new") == ["new one"]


async def test_invalid_mastery_filter_is_rejected(auth_client: AsyncClient) -> None:
    response = await auth_client.get(TERMS, params={"mastery": "done"})

    assert response.status_code == 422
