"""Unidade de trabalho do enriquecimento: um termo por vez, na ordem da fila (ADR 0014)."""

import structlog
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Term
from app.application.enrichment.process import (
    ProcessingConfig,
    claim_next,
    mark_failed,
    run_processing,
)
from app.application.session import SessionFactory
from app.domain.terms import TermStatus
from app.ports.clock import Clock
from app.ports.llm import LLMProvider

logger = structlog.get_logger(__name__)


async def reset_interrupted(db: AsyncSession) -> int:
    """Termos que ficaram `enriching` numa queda voltam para a fila na mesma posição."""
    result = await db.execute(
        update(Term)
        .where(Term.status == TermStatus.ENRICHING)
        .values(status=TermStatus.PENDING, processing_id=None)
        .returning(Term.id)
    )
    count = len(result.all())
    await db.commit()
    return count


async def process_next(
    session_factory: SessionFactory, llm: LLMProvider, clock: Clock, config: ProcessingConfig
) -> bool:
    """Processa o próximo termo da fila. `False` quando não há termo disponível."""
    async with session_factory() as db:
        claimed = await claim_next(db, clock.now())
        if claimed is None:
            return False
        try:
            await run_processing(db, claimed, llm, clock, config)
            return True
        except Exception:
            logger.exception("enrichment_unexpected_error", term_id=str(claimed.term_id))
            await db.rollback()
    # Sessão nova: a anterior pode ter ficado inutilizável pelo erro.
    async with session_factory() as db:
        await mark_failed(db, claimed, clock, "unexpected_error", "unexpected error; see logs")
    return True
