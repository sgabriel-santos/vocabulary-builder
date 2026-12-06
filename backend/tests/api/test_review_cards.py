"""Suspender/reativar e bloco "Revisão" do detalhe (RF-003, RF-016, RN-013, RN-019)."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Card, User, UserSettings
from app.domain.review import Phase
from app.domain.terms import TermStatus
from tests.factories import make_card, make_enrichment, make_term
from tests.fakes.clock import FakeClock

SESSION = "/api/v1/review/session"
DAY = timedelta(days=1)


async def _card(db: AsyncSession, user: User, text: str = "give up", **card: Any) -> Card:
    term = await make_term(db, user, text)
    term.status = TermStatus.READY
    await make_enrichment(db, term)
    return await make_card(db, term, **card)


def _in_review(due_at: datetime, *, stability: float = 10.0, lapses: int = 0) -> dict[str, Any]:
    return {
        "phase": Phase.REVIEW,
        "step": None,
        "stability": stability,
        "difficulty": 5.0,
        "due_at": due_at,
        "last_review_at": due_at - 4 * DAY,
        "reps": 3,
        "lapses": lapses,
    }


async def _patch(client: AsyncClient, card: Card, suspended: bool) -> dict[str, Any]:
    response = await client.patch(f"/api/v1/cards/{card.id}", json={"suspended": suspended})
    assert response.status_code == 200
    body: dict[str, Any] = response.json()
    return body


async def test_suspend_takes_the_card_out_and_reactivate_brings_it_back_due(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    card = await _card(db_session, user, **_in_review(fake_clock.now() - 2 * DAY))

    suspended = await _patch(auth_client, card, True)

    assert suspended == {
        "card_id": str(card.id),
        "version": 2,
        "mastery": "review",
        "strength": 3,
        "suspended": True,
        "lapses": 0,
        "due_in_days": -2,
    }
    assert (await auth_client.get(SESSION)).json()["card"] is None

    fake_clock.advance(5 * DAY)
    reactivated = await _patch(auth_client, card, False)

    assert (reactivated["version"], reactivated["suspended"]) == (3, False)
    assert reactivated["due_in_days"] == -7
    assert (await auth_client.get(SESSION)).json()["card"]["card_id"] == str(card.id)


async def test_repeating_the_same_value_changes_nothing(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    card = await _card(db_session, user)

    await _patch(auth_client, card, True)
    again = await _patch(auth_client, card, True)
    active = await _patch(auth_client, await _card(db_session, user, "other"), False)

    assert (again["version"], again["suspended"]) == (2, True)
    assert (active["version"], active["suspended"]) == (1, False)


async def test_patch_of_other_users_or_unknown_card_is_not_found(
    auth_client: AsyncClient, db_session: AsyncSession, other_user: User
) -> None:
    theirs = await _card(db_session, other_user, "theirs")

    for card_id in (theirs.id, uuid.uuid4()):
        response = await auth_client.patch(f"/api/v1/cards/{card_id}", json={"suspended": True})
        assert response.status_code == 404
        assert response.json() == {"detail": {"code": "card_not_found"}}
    assert theirs.suspended is False


async def test_patch_requires_a_boolean(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    card = await _card(db_session, user)

    response = await auth_client.patch(f"/api/v1/cards/{card.id}", json={})

    assert response.status_code == 422


# 23:30 em Brasília: o vencimento conta pelo dia de Brasília, não por períodos de 24 h.
LATE_NIGHT = datetime(2026, 1, 2, 2, 30, tzinfo=UTC)


@pytest.mark.parametrize(
    ("due_at", "expected"),
    [
        (LATE_NIGHT - timedelta(hours=10), 0),
        (LATE_NIGHT + timedelta(minutes=40), 1),
        (LATE_NIGHT + 4 * DAY, 4),
        (LATE_NIGHT - 3 * DAY, -3),
    ],
)
async def test_detail_shows_next_review_in_business_days(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    fake_clock: FakeClock,
    due_at: datetime,
    expected: int,
) -> None:
    fake_clock.advance(LATE_NIGHT - fake_clock.now())
    card = await _card(db_session, user, **_in_review(due_at))

    review = (await auth_client.get(f"/api/v1/terms/{card.term_id}")).json()["review"]

    assert review["due_in_days"] == expected


async def test_detail_of_new_card_and_of_term_without_card(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    card = await _card(db_session, user)
    bare = await make_term(db_session, user, "no card")

    review = (await auth_client.get(f"/api/v1/terms/{card.term_id}")).json()["review"]
    without = (await auth_client.get(f"/api/v1/terms/{bare.id}")).json()["review"]

    assert review == {
        "card_id": str(card.id),
        "version": 1,
        "mastery": "new",
        "strength": 0,
        "suspended": False,
        "lapses": 0,
        "due_in_days": None,
    }
    assert without is None


async def test_detail_follows_the_thresholds(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    card = await _card(
        db_session, user, **_in_review(fake_clock.now() + DAY, stability=30.0, lapses=3)
    )
    url = f"/api/v1/terms/{card.term_id}"

    default = (await auth_client.get(url)).json()["review"]
    db_session.add(UserSettings(user_id=user.id, mastered_stability_days=21, leech_lapses=2))
    await db_session.flush()
    custom = (await auth_client.get(url)).json()["review"]

    assert (default["mastery"], default["strength"], default["lapses"]) == ("review", 4, 3)
    assert (custom["mastery"], custom["strength"]) == ("mastered", 5)
