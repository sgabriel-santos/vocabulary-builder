"""Laço do worker de enriquecimento: um termo por vez, na ordem da fila (ADR 0014)."""

import asyncio
import contextlib
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from pathlib import Path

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
from app.domain.terms import TermStatus
from app.ports.clock import Clock
from app.ports.llm import LLMProvider

logger = structlog.get_logger(__name__)

type SessionFactory = Callable[[], AbstractAsyncContextManager[AsyncSession]]

# Bem abaixo dos 60 s tolerados pelo healthcheck do compose.
HEARTBEAT_SECONDS = 10.0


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


async def _heartbeat(path: Path, interval: float) -> None:
    # Prova que o processo e o event loop estão vivos, mesmo durante uma chamada longa ao LLM.
    while True:
        await asyncio.to_thread(path.touch)
        await asyncio.sleep(interval)


async def run_worker(
    session_factory: SessionFactory,
    llm: LLMProvider,
    clock: Clock,
    config: ProcessingConfig,
    *,
    stop: asyncio.Event,
    poll_seconds: float,
    heartbeat_path: Path,
    heartbeat_seconds: float = HEARTBEAT_SECONDS,
) -> None:
    """Roda até `stop` ser ligado; o termo em curso termina antes de sair."""
    async with session_factory() as db:
        reset = await reset_interrupted(db)
    logger.info("enrichment_worker_started", reset_terms=reset, model=llm.model)

    heartbeat = asyncio.create_task(_heartbeat(heartbeat_path, heartbeat_seconds))
    try:
        while not stop.is_set():
            try:
                processed = await process_next(session_factory, llm, clock, config)
            except Exception:
                # Ex.: banco indisponível. Tenta de novo na próxima volta.
                logger.exception("enrichment_worker_iteration_failed")
                processed = False
            if not processed:
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(stop.wait(), timeout=poll_seconds)
    finally:
        heartbeat.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await heartbeat
        logger.info("enrichment_worker_stopped")
