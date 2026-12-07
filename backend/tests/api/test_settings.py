"""Configurações de IA (RF-017, RF-018, RN-015, RN-017) e de revisão (E3: RF-017, RN-015)."""

import uuid
from datetime import timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Card, Term, User, UserSettings
from app.domain.terms import TermStatus
from tests.factories import make_call_log, make_card, make_term, set_daily_limit
from tests.fakes.clock import FakeClock

SETTINGS = "/api/v1/settings"
REVIEW_DEFAULTS = {
    "desired_retention": "0.90",
    "new_cards_per_day": 10,
    "reviews_per_day": 100,
    "mastered_stability_days": 60,
    "leech_lapses": 5,
}
VALID = {
    "cefr_level": "B2",
    "interests": "  tecnologia, futebol ",
    "daily_cost_limit_usd": "1.25",
    **REVIEW_DEFAULTS,
}


async def test_get_returns_defaults_without_saved_settings(auth_client: AsyncClient) -> None:
    response = await auth_client.get(SETTINGS)

    assert response.status_code == 200
    body = response.json()
    assert (body["cefr_level"], body["interests"]) == ("B1", None)
    assert float(body["daily_cost_limit_usd"]) == 0.5
    assert float(body["spent_today_usd"]) == 0
    assert body["avg_cost_per_term_usd"] is None
    assert {k: body[k] for k in REVIEW_DEFAULTS} == REVIEW_DEFAULTS


async def test_put_persists_and_get_reflects(auth_client: AsyncClient) -> None:
    saved = await auth_client.put(SETTINGS, json=VALID)
    read = await auth_client.get(SETTINGS)

    assert saved.status_code == 200
    for body in (saved.json(), read.json()):
        assert (body["cefr_level"], body["interests"]) == ("B2", "tecnologia, futebol")
        assert body["daily_cost_limit_usd"] == "1.25"


async def test_put_accepts_a_json_number_and_clears_empty_interests(
    auth_client: AsyncClient,
) -> None:
    response = await auth_client.put(
        SETTINGS,
        json={
            "cefr_level": "C1",
            "interests": "  ",
            "daily_cost_limit_usd": 0.5,
            **REVIEW_DEFAULTS,
        },
    )

    assert response.json()["interests"] is None
    assert response.json()["daily_cost_limit_usd"] == "0.50"


@pytest.mark.parametrize(
    ("overrides", "error"),
    [
        ({"cefr_level": "D1"}, {"code": "invalid_cefr", "field": "cefr_level"}),
        ({"interests": "x" * 501}, {"code": "too_long", "field": "interests", "max": 500}),
        (
            {"daily_cost_limit_usd": "10.01"},
            {"code": "invalid_cost_limit", "field": "daily_cost_limit_usd"},
        ),
        (
            {"daily_cost_limit_usd": "-0.01"},
            {"code": "invalid_cost_limit", "field": "daily_cost_limit_usd"},
        ),
        (
            {"daily_cost_limit_usd": "0.505"},
            {"code": "invalid_cost_limit", "field": "daily_cost_limit_usd"},
        ),
    ],
)
async def test_put_validation_errors(
    auth_client: AsyncClient, overrides: dict[str, Any], error: dict[str, Any]
) -> None:
    response = await auth_client.put(SETTINGS, json=VALID | overrides)

    assert response.status_code == 422
    assert response.json() == {"detail": error}
    assert (await auth_client.get(SETTINGS)).json()["cefr_level"] == "B1"


async def test_put_persists_review_settings(auth_client: AsyncClient) -> None:
    review = {
        "desired_retention": "0.85",
        "new_cards_per_day": 0,
        "reviews_per_day": 500,
        "mastered_stability_days": 14,
        "leech_lapses": 20,
    }

    saved = await auth_client.put(SETTINGS, json=VALID | review)
    read = await auth_client.get(SETTINGS)

    assert saved.status_code == 200
    for body in (saved.json(), read.json()):
        assert {k: body[k] for k in review} == review


def _review_error(field: str, code: str) -> dict[str, Any]:
    return {"code": code, "field": field}


@pytest.mark.parametrize(
    ("overrides", "error"),
    [
        ({"desired_retention": "0.79"}, _review_error("desired_retention", "invalid_retention")),
        ({"desired_retention": "0.98"}, _review_error("desired_retention", "invalid_retention")),
        ({"desired_retention": "0.925"}, _review_error("desired_retention", "invalid_retention")),
        ({"new_cards_per_day": -1}, _review_error("new_cards_per_day", "invalid_new_per_day")),
        ({"new_cards_per_day": 51}, _review_error("new_cards_per_day", "invalid_new_per_day")),
        ({"reviews_per_day": 9}, _review_error("reviews_per_day", "invalid_reviews_per_day")),
        ({"reviews_per_day": 501}, _review_error("reviews_per_day", "invalid_reviews_per_day")),
        (
            {"mastered_stability_days": 13},
            _review_error("mastered_stability_days", "invalid_mastered_threshold"),
        ),
        (
            {"mastered_stability_days": 366},
            _review_error("mastered_stability_days", "invalid_mastered_threshold"),
        ),
        ({"leech_lapses": 1}, _review_error("leech_lapses", "invalid_leech_threshold")),
        ({"leech_lapses": 21}, _review_error("leech_lapses", "invalid_leech_threshold")),
    ],
)
async def test_put_review_validation_errors(
    auth_client: AsyncClient, overrides: dict[str, Any], error: dict[str, Any]
) -> None:
    response = await auth_client.put(SETTINGS, json=VALID | overrides)

    assert response.status_code == 422
    assert response.json() == {"detail": error}
    assert (await auth_client.get(SETTINGS)).json()["cefr_level"] == "B1"


async def test_put_requires_review_fields(auth_client: AsyncClient) -> None:
    body = {k: v for k, v in VALID.items() if k != "leech_lapses"}

    assert (await auth_client.put(SETTINGS, json=body)).status_code == 422


async def test_changing_retention_keeps_card_due_dates(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    term = await make_term(db_session, user, "give up")
    due = fake_clock.now() + timedelta(days=9)
    card = await make_card(
        db_session, term, phase="review", step=None, stability=9.0, difficulty=5.0,
        due_at=due, reps=3,
    )  # fmt: skip

    await auth_client.put(SETTINGS, json=VALID | {"desired_retention": "0.95"})

    stored = await db_session.scalar(
        select(Card).where(Card.id == card.id).execution_options(populate_existing=True)
    )
    assert stored is not None
    assert (stored.due_at, stored.stability, stored.version) == (due, 9.0, 1)


async def test_spent_today_and_average_cost(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    now = fake_clock.now()
    first, second = uuid.uuid4(), uuid.uuid4()
    await make_call_log(db_session, user, "0.002", now, processing_id=first, outcome="ready")
    await make_call_log(db_session, user, "0.001", now, processing_id=second, outcome="ready")
    await make_call_log(db_session, user, "0.003", now, processing_id=second, outcome="ready")
    await make_call_log(db_session, user, "0.010", now - timedelta(days=2))

    body = (await auth_client.get(SETTINGS)).json()

    assert float(body["spent_today_usd"]) == pytest.approx(0.006)
    # (0,002 + 0,001 + 0,003) / 2 processamentos concluídos.
    assert float(body["avg_cost_per_term_usd"]) == pytest.approx(0.003)


async def test_put_does_not_reprocess_any_term(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await make_term(db_session, user, "give up")
    term.status = TermStatus.READY
    await db_session.flush()

    await auth_client.put(SETTINGS, json=VALID)

    status = await db_session.scalar(
        select(Term.status).where(Term.id == term.id).execution_options(populate_existing=True)
    )
    assert status == TermStatus.READY


async def test_settings_are_isolated_per_user(
    auth_client: AsyncClient, db_session: AsyncSession, other_user: User, fake_clock: FakeClock
) -> None:
    await set_daily_limit(db_session, other_user, "9.00")
    await make_call_log(db_session, other_user, "0.50", fake_clock.now(), outcome="ready")

    body = (await auth_client.get(SETTINGS)).json()

    assert float(body["daily_cost_limit_usd"]) == 0.5
    assert float(body["spent_today_usd"]) == 0
    assert body["avg_cost_per_term_usd"] is None


async def test_settings_require_session(client: AsyncClient) -> None:
    assert (await client.get(SETTINGS)).status_code == 401
    assert (await client.put(SETTINGS, json=VALID)).status_code == 401


# --- Áudio (E4: RF-010) ---


async def test_autoplay_is_off_by_default(auth_client: AsyncClient) -> None:
    body = (await auth_client.get(SETTINGS)).json()

    assert (body["autoplay_term"], body["autoplay_sentence"]) == (False, False)


@pytest.mark.parametrize(
    "autoplay",
    [
        {"autoplay_term": True},
        {"autoplay_sentence": True},
        {"autoplay_term": True, "autoplay_sentence": True},
    ],
)
async def test_put_turns_autoplay_on(auth_client: AsyncClient, autoplay: dict[str, bool]) -> None:
    saved = await auth_client.put(SETTINGS, json=VALID | autoplay)
    read = await auth_client.get(SETTINGS)

    expected = {"autoplay_term": False, "autoplay_sentence": False} | autoplay
    for body in (saved.json(), read.json()):
        assert {k: body[k] for k in expected} == expected


async def test_put_without_autoplay_keeps_saved_values(auth_client: AsyncClient) -> None:
    await auth_client.put(SETTINGS, json=VALID | {"autoplay_term": True})
    await auth_client.put(SETTINGS, json=VALID | {"autoplay_sentence": True})
    body = (await auth_client.put(SETTINGS, json=VALID | {"interests": "music"})).json()

    assert (body["autoplay_term"], body["autoplay_sentence"]) == (True, True)
    assert body["interests"] == "music"


async def test_put_turns_autoplay_off(auth_client: AsyncClient) -> None:
    on = {"autoplay_term": True, "autoplay_sentence": True}
    await auth_client.put(SETTINGS, json=VALID | on)

    body = (await auth_client.put(SETTINGS, json=VALID | {"autoplay_term": False})).json()

    assert (body["autoplay_term"], body["autoplay_sentence"]) == (False, True)


async def test_put_autoplay_with_invalid_type_is_rejected(auth_client: AsyncClient) -> None:
    response = await auth_client.put(SETTINGS, json=VALID | {"autoplay_term": "maybe"})

    assert response.status_code == 422
    assert (await auth_client.get(SETTINGS)).json()["autoplay_term"] is False


async def test_put_autoplay_updates_updated_at(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    await auth_client.put(SETTINGS, json=VALID)
    fake_clock.advance(timedelta(hours=1))

    await auth_client.put(SETTINGS, json=VALID | {"autoplay_sentence": True})

    row = await db_session.scalar(
        select(UserSettings)
        .where(UserSettings.user_id == user.id)
        .execution_options(populate_existing=True)
    )
    assert row is not None
    assert (row.autoplay_sentence, row.updated_at) == (True, fake_clock.now())


async def test_autoplay_is_isolated_per_user(
    auth_client: AsyncClient, db_session: AsyncSession, other_user: User
) -> None:
    db_session.add(UserSettings(user_id=other_user.id, autoplay_term=True, autoplay_sentence=True))
    await db_session.flush()

    body = (await auth_client.get(SETTINGS)).json()

    assert (body["autoplay_term"], body["autoplay_sentence"]) == (False, False)
