"""`POST /terms/suggestions` (blueprint F-24 §4.1)."""

import json
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import User
from app.api.deps import suggestion_llm_provider
from app.ports.llm import LLMConfigError, LLMResult
from tests.factories import make_call_log, make_service_limits, make_term, set_daily_limit
from tests.fakes.clock import FakeClock
from tests.fakes.llm import FakeLLMProvider, fake_result

URL = "/api/v1/terms/suggestions"
BODY = {"language": "en", "text": "  ficar   de olho "}


def _response(outcome: str = "suggestions", *suggestions: dict[str, Any]) -> LLMResult:
    return fake_result(json.dumps({"outcome": outcome, "suggestions": list(suggestions)}))


@pytest.fixture
def llm(app: FastAPI) -> FakeLLMProvider:
    llm = FakeLLMProvider()
    app.dependency_overrides[suggestion_llm_provider] = lambda: llm
    return llm


async def test_suggestions_with_an_existing_term(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, llm: FakeLLMProvider
) -> None:
    term = await make_term(db_session, user, "watch")
    llm.add(
        _response(
            "suggestions",
            {"expression": "keep an eye on", "distinction_pt": "Vigiar"},
            {"expression": "watch", "distinction_pt": "Assistir"},
        )
    )

    response = await auth_client.post(URL, json=BODY)

    assert response.status_code == 200, response.text
    assert response.headers["Cache-Control"] == "no-store"
    common = {"explanation_pt": None, "romanization": None, "speech_level": None}
    assert response.json() == {
        "language": "en",
        "outcome": "suggestions",
        "suggestions": [
            common
            | {"expression": "keep an eye on", "distinction_pt": "Vigiar", "existing_term": None},
            common
            | {
                "expression": "watch",
                "distinction_pt": "Assistir",
                "existing_term": {"id": str(term.id), "text": "watch"},
            },
        ],
    }
    [call] = llm.calls
    assert call.user.endswith('"ficar de olho"')


@pytest.mark.parametrize("outcome", ["unrecognized", "full_sentence"])
async def test_outcome_without_suggestions(
    auth_client: AsyncClient, llm: FakeLLMProvider, outcome: str
) -> None:
    llm.add(_response(outcome))

    response = await auth_client.post(URL, json=BODY)

    assert response.status_code == 200, response.text
    assert response.json() == {"language": "en", "outcome": outcome, "suggestions": []}


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"language": "en", "text": "   "}, "source_text_invalid"),
        ({"language": "en", "text": "?!"}, "source_text_invalid"),
        ({"language": "en", "text": "a" * 101}, "source_text_invalid"),
        ({"language": "ko", "text": "bom dia"}, "language_not_studied"),
    ],
)
async def test_invalid_request(
    auth_client: AsyncClient, llm: FakeLLMProvider, body: dict[str, str], code: str
) -> None:
    response = await auth_client.post(URL, json=body)

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == code
    assert llm.calls == []


async def test_daily_limit_reached(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    fake_clock: FakeClock,
    llm: FakeLLMProvider,
) -> None:
    await set_daily_limit(db_session, user, "0.10")
    await make_call_log(db_session, user, "0.20", fake_clock.now())

    response = await auth_client.post(URL, json=BODY)

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "daily_limit_reached"
    assert llm.calls == []


async def test_global_limit_pauses_the_ai(
    auth_client: AsyncClient, db_session: AsyncSession, llm: FakeLLMProvider
) -> None:
    await make_service_limits(db_session, "0")

    response = await auth_client.post(URL, json=BODY)

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "ai_paused"
    assert llm.calls == []


async def test_provider_failure(auth_client: AsyncClient, llm: FakeLLMProvider) -> None:
    llm.add(LLMConfigError("auth", "bad key"))

    response = await auth_client.post(URL, json=BODY)

    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "suggestion_unavailable"


async def test_requires_session(client: AsyncClient, llm: FakeLLMProvider) -> None:
    response = await client.post(URL, json=BODY)

    assert response.status_code == 401
    assert llm.calls == []
