"""Reprocessamento manual e "reprocessar todos com falha" (RF-004, RF-005, RN-014)."""

import uuid
from datetime import timedelta
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Term, User
from app.domain.terms import TermStatus
from tests.factories import (
    DEFAULT_CREATED_AT,
    make_call_log,
    make_enrichment,
    make_term,
    set_daily_limit,
)
from tests.fakes.clock import FakeClock

TERMS = "/api/v1/terms"
QUEUED_BEFORE = DEFAULT_CREATED_AT - timedelta(days=1)


async def _term(
    db: AsyncSession, user: User, text: str = "give up", status: TermStatus = TermStatus.READY
) -> Term:
    term = await make_term(db, user, text)
    term.status = status
    term.queued_at = QUEUED_BEFORE
    await db.flush()
    return term


async def _reload(db: AsyncSession, term_id: uuid.UUID) -> Term:
    term = await db.scalar(
        select(Term).where(Term.id == term_id).execution_options(populate_existing=True)
    )
    assert term is not None
    return term


@pytest.mark.parametrize("status", [TermStatus.READY, TermStatus.FAILED, TermStatus.UNRECOGNIZED])
async def test_reprocess_requeues_term(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    fake_clock: FakeClock,
    status: TermStatus,
) -> None:
    term = await _term(db_session, user, status=status)

    response = await auth_client.post(f"{TERMS}/{term.id}/reprocess")

    assert response.status_code == 200
    assert response.json()["status"] == "pending"
    stored = await _reload(db_session, term.id)
    assert (stored.status, stored.queued_at) == (TermStatus.PENDING, fake_clock.now())


async def test_reprocess_ignores_manual_edits(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _term(db_session, user)
    await make_enrichment(db_session, term, edited=True)

    response = await auth_client.post(f"{TERMS}/{term.id}/reprocess")

    assert response.json()["status"] == "pending"


@pytest.mark.parametrize("status", [TermStatus.PENDING, TermStatus.ENRICHING])
async def test_reprocess_of_term_in_progress_is_a_conflict(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, status: TermStatus
) -> None:
    term = await _term(db_session, user, status=status)

    response = await auth_client.post(f"{TERMS}/{term.id}/reprocess")

    assert (response.status_code, response.json()) == (
        409,
        {"detail": {"code": "term_processing"}},
    )
    assert (await _reload(db_session, term.id)).queued_at == QUEUED_BEFORE


@pytest.mark.parametrize(
    ("limit", "spent", "code"),
    [("0.50", "0.50", "daily_limit_reached"), ("0.00", "0.00", "ai_paused")],
)
async def test_reprocess_is_refused_when_daily_limit_is_reached(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    fake_clock: FakeClock,
    limit: str,
    spent: str,
    code: str,
) -> None:
    term = await _term(db_session, user, status=TermStatus.FAILED)
    await set_daily_limit(db_session, user, limit)
    if spent != "0.00":
        await make_call_log(db_session, user, spent, fake_clock.now())

    single = await auth_client.post(f"{TERMS}/{term.id}/reprocess")
    bulk = await auth_client.post(f"{TERMS}/reprocess-failed")

    for response in (single, bulk):
        assert response.status_code == 409
        detail = response.json()["detail"]
        assert detail["code"] == code
        if code == "ai_paused":
            continue
        # Decimais vêm como string; compara o valor, não a escala.
        assert (Decimal(detail["spent"]), Decimal(detail["limit"])) == (
            Decimal(spent),
            Decimal(limit),
        )
    assert (await _reload(db_session, term.id)).status == TermStatus.FAILED


async def test_reprocess_failed_requeues_only_own_failed_terms(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    other_user: User,
    fake_clock: FakeClock,
) -> None:
    failed = [await _term(db_session, user, f"term {i}", TermStatus.FAILED) for i in range(2)]
    ready = await _term(db_session, user, "ready", TermStatus.READY)
    foreign = await _term(db_session, other_user, "foreign", TermStatus.FAILED)

    response = await auth_client.post(f"{TERMS}/reprocess-failed")

    assert (response.status_code, response.json()) == (200, {"requeued": 2})
    for term in failed:
        stored = await _reload(db_session, term.id)
        assert (stored.status, stored.queued_at) == (TermStatus.PENDING, fake_clock.now())
    assert (await _reload(db_session, ready.id)).status == TermStatus.READY
    assert (await _reload(db_session, foreign.id)).status == TermStatus.FAILED


async def test_reprocess_of_other_users_term_is_not_found(
    auth_client: AsyncClient, db_session: AsyncSession, other_user: User
) -> None:
    term = await _term(db_session, other_user)

    assert (await auth_client.post(f"{TERMS}/{term.id}/reprocess")).status_code == 404
