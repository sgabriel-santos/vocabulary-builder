"""Pedidos manuais com um dos limites atingido (RN-011, critério 6)."""

import uuid

import pytest
from fastapi import FastAPI
from httpx import AsyncClient, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import User
from app.api.deps import practice_llm_provider
from app.domain.audio import AudioStatus
from app.domain.review import Phase
from app.domain.terms import TermStatus
from tests.factories import (
    make_audio_clip,
    make_call_log,
    make_card,
    make_enrichment,
    make_service_limits,
    make_term,
    set_daily_limit,
)
from tests.fakes.clock import FakeClock
from tests.fakes.llm import FakeLLMProvider


@pytest.fixture
def llm(app: FastAPI) -> FakeLLMProvider:
    llm = FakeLLMProvider()
    app.dependency_overrides[practice_llm_provider] = lambda: llm
    return llm


def _code(response: Response) -> str:
    assert response.status_code == 409, response.text
    code: str = response.json()["detail"]["code"]
    return code


@pytest.mark.parametrize(
    ("monthly", "code"), [("20.00", "daily_limit_reached"), ("0.20", "ai_paused")]
)
async def test_ai_requests_are_refused_but_study_and_capture_work(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    fake_clock: FakeClock,
    llm: FakeLLMProvider,
    monthly: str,
    code: str,
) -> None:
    await set_daily_limit(db_session, user, "0.20")
    await make_service_limits(db_session, monthly)
    await make_call_log(db_session, user, "0.20", fake_clock.now())
    failed = await make_term(db_session, user, "look after")
    failed.status = TermStatus.FAILED
    term = await make_term(db_session, user, "give up")
    term.status = TermStatus.READY
    await make_enrichment(db_session, term)
    card = await make_card(
        db_session,
        term,
        phase=Phase.REVIEW,
        step=None,
        stability=5.0,
        difficulty=5.0,
        reps=3,
        due_at=fake_clock.now(),
        last_review_at=fake_clock.now(),
    )
    clip = await make_audio_clip(db_session, user, "give up", status=AudioStatus.FAILED, attempts=3)

    refused = [
        await auth_client.post(
            "/api/v1/practice/attempts", json={"term_ids": [str(term.id)], "text": "I give up."}
        ),
        await auth_client.post(f"/api/v1/terms/{term.id}/reprocess"),
        await auth_client.post("/api/v1/terms/reprocess-failed"),
        await auth_client.post(f"/api/v1/audio/{clip.id}/retry"),
    ]

    assert [_code(response) for response in refused] == [code] * 4
    assert llm.calls == []
    graded = await auth_client.post(
        f"/api/v1/cards/{card.id}/reviews",
        json={"rating": "good", "duration_ms": 1000, "version": card.version},
    )
    captured = await auth_client.post("/api/v1/terms", json={"term": f"word {uuid.uuid4().hex}"})
    assert (graded.status_code, captured.status_code) == (200, 201)


async def test_another_account_spending_pauses_the_ai(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    other_user: User,
    fake_clock: FakeClock,
) -> None:
    await make_service_limits(db_session, "1.00")
    await make_call_log(db_session, other_user, "1.00", fake_clock.now())

    response = await auth_client.post("/api/v1/terms/reprocess-failed")

    assert response.json() == {"detail": {"code": "ai_paused"}}
    assert response.status_code == 409
