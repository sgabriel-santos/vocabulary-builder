"""Avaliação de uma frase pela IA, com o usuário esperando na tela (RN-009, RN-010).

No máximo duas chamadas por envio: falha transitória → uma retentativa; resposta fora do
schema → uma chamada de correção. Cada chamada é registrada numa transação própria e entra
no gasto do dia, seja qual for o desfecho.
"""

import asyncio
import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import NoReturn

import structlog
from sqlalchemy import insert

from app.adapters.db.models import ProviderCallLog
from app.adapters.db.models.provider_call_log import ERROR_MESSAGE_MAX
from app.application.practice.config import PracticeConfig
from app.application.practice.errors import EvaluationUnavailable
from app.application.practice.prompt import EvaluationPrompt, repair_instruction
from app.application.session import SessionFactory
from app.domain.enrichment import ProviderOperation, estimate_cost
from app.domain.practice import (
    EvaluationValidationError,
    SentenceEvaluation,
    evaluation_json_schema,
    validate_evaluation,
)
from app.ports.clock import Clock
from app.ports.llm import (
    LLMConfigError,
    LLMError,
    LLMProvider,
    LLMResult,
    LLMTransientError,
    RepairTurn,
)

logger = structlog.get_logger(__name__)

MAX_CALLS = 2


@dataclass(frozen=True)
class EvaluationOutcome:
    evaluation: SentenceEvaluation
    processing_id: uuid.UUID
    calls: int
    cost_usd: Decimal
    latency_ms: int


@dataclass
class _Tally:
    calls: int = 0
    cost_usd: Decimal = Decimal(0)
    latency_ms: int = 0


async def evaluate_sentence(
    session_factory: SessionFactory,
    llm: LLMProvider,
    clock: Clock,
    config: PracticeConfig,
    *,
    user_id: uuid.UUID,
    prompt: EvaluationPrompt,
    term_count: int,
) -> EvaluationOutcome:
    """Levanta `EvaluationUnavailable` quando as chamadas permitidas se esgotam."""
    processing_id = uuid.uuid7()
    schema = evaluation_json_schema()
    history: list[RepairTurn] = []
    operation = ProviderOperation.EVALUATE_SENTENCE
    tally = _Tally()

    async def log(outcome: LLMResult | LLMError) -> None:
        tally.calls += 1
        tally.latency_ms += outcome.latency_ms
        tally.cost_usd += await _log_call(
            session_factory, llm, clock, config, user_id, processing_id, operation, outcome
        )

    while tally.calls < MAX_CALLS:
        try:
            response = await llm.generate_json(
                system=prompt.system, user=prompt.user, json_schema=schema, history=history
            )
        except LLMTransientError as error:
            await log(error)
            if tally.calls < MAX_CALLS:
                await asyncio.sleep(config.retry_delay_seconds)
                continue
            _fail(processing_id, tally, error.code)
        except LLMConfigError as error:
            await log(error)
            _fail(processing_id, tally, error.code)

        await log(response)
        try:
            evaluation = validate_evaluation(response.text, term_count)
        except EvaluationValidationError as error:
            if tally.calls >= MAX_CALLS:
                _fail(processing_id, tally, "invalid_response")
            history = [RepairTurn(response.text, repair_instruction(error.message))]
            operation = ProviderOperation.EVALUATE_SENTENCE_REPAIR
            continue
        return EvaluationOutcome(
            evaluation, processing_id, tally.calls, tally.cost_usd, tally.latency_ms
        )
    _fail(processing_id, tally, "invalid_response")  # inalcançável: o laço sempre sai antes


def _fail(processing_id: uuid.UUID, tally: _Tally, code: str) -> NoReturn:
    # Só códigos e contagens: nada do texto do usuário nem da resposta vai para o log.
    logger.warning(
        "practice_evaluation_failed",
        processing_id=str(processing_id),
        error_code=code,
        calls=tally.calls,
        cost_usd=str(tally.cost_usd),
    )
    raise EvaluationUnavailable(code)


async def _log_call(
    session_factory: SessionFactory,
    llm: LLMProvider,
    clock: Clock,
    config: PracticeConfig,
    user_id: uuid.UUID,
    processing_id: uuid.UUID,
    operation: ProviderOperation,
    outcome: LLMResult | LLMError,
) -> Decimal:
    error = outcome if isinstance(outcome, LLMError) else None
    cost = estimate_cost(
        outcome.input_tokens,
        outcome.output_tokens,
        config.input_usd_per_mtok,
        config.output_usd_per_mtok,
    )
    async with session_factory() as db:
        await db.execute(
            insert(ProviderCallLog).values(
                id=uuid.uuid7(),
                user_id=user_id,
                term_id=None,
                processing_id=processing_id,
                provider=llm.provider,
                model=llm.model,
                operation=operation,
                input_tokens=outcome.input_tokens,
                output_tokens=outcome.output_tokens,
                latency_ms=outcome.latency_ms,
                estimated_cost_usd=cost,
                success=error is None,
                error_code=error.code if error else None,
                error_message=error.message[:ERROR_MESSAGE_MAX] if error else None,
                created_at=clock.now(),
            )
        )
        await db.commit()
    return cost
