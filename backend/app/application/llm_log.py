"""Registro de cada chamada ao LLM em `provider_call_logs` (base do gasto diário)."""

import uuid
from decimal import Decimal

from sqlalchemy import insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import ProviderCallLog, Term
from app.adapters.db.models.provider_call_log import ERROR_MESSAGE_MAX
from app.domain.enrichment import ProviderOperation, estimate_cost
from app.ports.clock import Clock
from app.ports.llm import LLMError, LLMProvider, LLMResult


async def log_llm_call(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    term_id: uuid.UUID | None,
    processing_id: uuid.UUID,
    llm: LLMProvider,
    clock: Clock,
    input_usd_per_mtok: Decimal,
    output_usd_per_mtok: Decimal,
    operation: ProviderOperation,
    outcome: LLMResult | LLMError,
    keep_error_message: bool = True,
) -> None:
    """Grava a chamada numa transação própria: o gasto conta seja qual for o desfecho."""
    error = outcome if isinstance(outcome, LLMError) else None
    await db.execute(
        insert(ProviderCallLog).values(
            id=uuid.uuid7(),
            user_id=user_id,
            # Subconsulta: o termo pode ter sido excluído durante a chamada (FK).
            term_id=select(Term.id).where(Term.id == term_id).scalar_subquery(),
            processing_id=processing_id,
            provider=llm.provider,
            model=llm.model,
            operation=operation,
            input_tokens=outcome.input_tokens,
            output_tokens=outcome.output_tokens,
            latency_ms=outcome.latency_ms,
            estimated_cost_usd=estimate_cost(
                outcome.input_tokens,
                outcome.output_tokens,
                input_usd_per_mtok,
                output_usd_per_mtok,
            ),
            success=error is None,
            error_code=error.code if error else None,
            error_message=(
                error.message[:ERROR_MESSAGE_MAX] if error and keep_error_message else None
            ),
            created_at=clock.now(),
        )
    )
    await db.commit()
