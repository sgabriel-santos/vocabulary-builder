"""Avaliação com retentativa e registro de cada chamada (RN-009, RN-010)."""

import contextlib
import json
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import ProviderCallLog, User
from app.application.enrichment.budget import avg_cost_per_term, spent_today
from app.application.practice.config import PracticeConfig
from app.application.practice.errors import EvaluationUnavailable
from app.application.practice.evaluate import EvaluationOutcome, evaluate_sentence
from app.application.practice.prompt import EvaluationPrompt
from app.domain.enrichment import ProcessingOutcome, ProviderOperation
from app.domain.practice import TermVerdict, evaluation_json_schema
from app.ports.llm import LLMConfigError, LLMError, LLMResult, LLMTransientError
from tests.factories import make_call_log, single_session_factory
from tests.fakes.clock import FakeClock
from tests.fakes.llm import FakeLLMProvider, fake_result

NOW = datetime(2026, 12, 9, 15, tzinfo=UTC)
CONFIG = PracticeConfig(
    input_usd_per_mtok=Decimal("0.30"),
    output_usd_per_mtok=Decimal("2.50"),
    retry_delay_seconds=0,
    recording_max_bytes=2_000_000,
)
PROMPT = EvaluationPrompt(system="system", user="user")
# 1000 tokens de entrada e 1000 de saída (fake_result) aos preços acima.
CALL_COST = Decimal("0.0028")


def _evaluation(term_count: int = 2, **overrides: Any) -> dict[str, Any]:
    evaluation: dict[str, Any] = {
        "terms": [
            {"term": n, "verdict": "good", "sense_used": "sense"}
            for n in reversed(range(1, term_count + 1))
        ],
        "corrections": [],
        "suggested_text": "I gave up because I was grumpy.",
        "naturalness": "natural",
        "comment_pt": "Muito bom.",
    }
    return evaluation | overrides


def _valid(term_count: int = 2) -> LLMResult:
    return fake_result(json.dumps(_evaluation(term_count)))


def _invalid() -> LLMResult:
    return fake_result(json.dumps(_evaluation(1)))  # falta o termo 2


@pytest.fixture
async def user(db_session: AsyncSession) -> User:
    user = User(email="evaluate@example.com", password_hash="x")
    db_session.add(user)
    await db_session.flush()
    return user


async def _evaluate(
    db: AsyncSession, user: User, llm: FakeLLMProvider, term_count: int = 2
) -> EvaluationOutcome:
    return await evaluate_sentence(
        single_session_factory(db),
        llm,
        FakeClock(NOW),
        CONFIG,
        user_id=user.id,
        prompt=PROMPT,
        term_count=term_count,
    )


async def _logs(db: AsyncSession) -> list[ProviderCallLog]:
    return list(
        await db.scalars(
            select(ProviderCallLog).order_by(ProviderCallLog.created_at, ProviderCallLog.id)
        )
    )


async def test_success_on_first_call(db_session: AsyncSession, user: User) -> None:
    llm = FakeLLMProvider([_valid()])

    outcome = await _evaluate(db_session, user, llm)

    assert [t.term for t in outcome.evaluation.terms] == [1, 2]
    assert outcome.evaluation.terms[0].verdict == TermVerdict.GOOD
    assert (outcome.calls, outcome.cost_usd, outcome.latency_ms) == (1, CALL_COST, 800)
    assert llm.calls[0].system == "system"
    assert llm.calls[0].user == "user"
    assert llm.calls[0].json_schema == evaluation_json_schema()
    assert llm.calls[0].history == []
    [log] = await _logs(db_session)
    assert log.operation == ProviderOperation.EVALUATE_SENTENCE
    assert (log.provider, log.model) == ("fake", "fake-model")
    assert (log.input_tokens, log.output_tokens, log.latency_ms) == (1000, 1000, 800)
    assert log.estimated_cost_usd == CALL_COST
    assert log.success is True
    assert log.processing_id == outcome.processing_id
    assert log.created_at == NOW


async def test_transient_failure_then_success(db_session: AsyncSession, user: User) -> None:
    llm = FakeLLMProvider([LLMTransientError("http_503", "unavailable", latency_ms=50), _valid()])

    outcome = await _evaluate(db_session, user, llm)

    assert outcome.calls == 2
    first, second = await _logs(db_session)
    assert (first.success, first.error_code, first.error_message) == (
        False,
        "http_503",
        "unavailable",
    )
    assert first.operation == second.operation == ProviderOperation.EVALUATE_SENTENCE
    assert second.success is True
    assert llm.calls[1].history == []


async def test_two_transient_failures_give_up(db_session: AsyncSession, user: User) -> None:
    llm = FakeLLMProvider(
        [LLMTransientError("timeout", "slow"), LLMTransientError("http_429", "busy")]
    )

    with pytest.raises(EvaluationUnavailable) as raised:
        await _evaluate(db_session, user, llm)

    assert raised.value.code == "http_429"
    assert [log.success for log in await _logs(db_session)] == [False, False]


async def test_invalid_response_then_valid_repair(db_session: AsyncSession, user: User) -> None:
    invalid = _invalid()
    llm = FakeLLMProvider([invalid, _valid()])

    outcome = await _evaluate(db_session, user, llm)

    assert outcome.calls == 2
    assert outcome.cost_usd == 2 * CALL_COST
    [turn] = llm.calls[1].history
    assert turn.previous_response == invalid.text
    assert "term 2 is missing from terms" in turn.repair_instruction
    first, second = await _logs(db_session)
    assert (first.operation, first.success) == (ProviderOperation.EVALUATE_SENTENCE, True)
    assert second.operation == ProviderOperation.EVALUATE_SENTENCE_REPAIR


async def test_two_invalid_responses_give_up(db_session: AsyncSession, user: User) -> None:
    llm = FakeLLMProvider([_invalid(), fake_result("not json")])

    with pytest.raises(EvaluationUnavailable) as raised:
        await _evaluate(db_session, user, llm)

    assert raised.value.code == "invalid_response"
    assert len(await _logs(db_session)) == 2


async def test_config_error_is_not_retried(db_session: AsyncSession, user: User) -> None:
    llm = FakeLLMProvider([LLMConfigError("missing_api_key", "no key"), _valid()])

    with pytest.raises(EvaluationUnavailable) as raised:
        await _evaluate(db_session, user, llm)

    assert raised.value.code == "missing_api_key"
    assert len(llm.calls) == 1
    [log] = await _logs(db_session)
    assert (log.success, log.error_code) == (False, "missing_api_key")


@pytest.mark.parametrize(
    "script",
    [
        [LLMTransientError("timeout", "slow"), _valid()],
        [_invalid(), _valid()],
        [LLMTransientError("timeout", "slow"), LLMTransientError("timeout", "slow")],
    ],
)
async def test_calls_share_processing_id_without_term_or_outcome(
    db_session: AsyncSession, user: User, script: list[LLMResult | LLMError]
) -> None:
    llm = FakeLLMProvider(list(script))

    with contextlib.suppress(EvaluationUnavailable):
        await _evaluate(db_session, user, llm)

    logs = await _logs(db_session)
    assert len(logs) == 2
    assert len({log.processing_id for log in logs}) == 1
    assert all(log.term_id is None and log.user_id == user.id for log in logs)
    assert all(log.processing_outcome is None for log in logs)


async def test_cost_counts_for_the_day_but_not_for_the_average(
    db_session: AsyncSession, user: User
) -> None:
    await make_call_log(db_session, user, "0.01", NOW, outcome=ProcessingOutcome.READY)
    average_before = await avg_cost_per_term(db_session, user.id, NOW)

    await _evaluate(db_session, user, FakeLLMProvider([_invalid(), _valid()]))

    assert await spent_today(db_session, user.id, NOW) == Decimal("0.01") + 2 * CALL_COST
    assert await avg_cost_per_term(db_session, user.id, NOW) == average_before
