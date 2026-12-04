"""Configurações de IA (RF-017, RF-018, RN-015, RN-017)."""

import uuid
from datetime import timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Term, User
from app.domain.terms import TermStatus
from tests.factories import make_call_log, make_term, set_daily_limit
from tests.fakes.clock import FakeClock

SETTINGS = "/api/v1/settings"
VALID = {"cefr_level": "B2", "interests": "  tecnologia, futebol ", "daily_cost_limit_usd": "1.25"}


async def test_get_returns_defaults_without_saved_settings(auth_client: AsyncClient) -> None:
    response = await auth_client.get(SETTINGS)

    assert response.status_code == 200
    body = response.json()
    assert (body["cefr_level"], body["interests"]) == ("B1", None)
    assert float(body["daily_cost_limit_usd"]) == 0.5
    assert float(body["spent_today_usd"]) == 0
    assert body["avg_cost_per_term_usd"] is None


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
        SETTINGS, json={"cefr_level": "C1", "interests": "  ", "daily_cost_limit_usd": 0.5}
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
