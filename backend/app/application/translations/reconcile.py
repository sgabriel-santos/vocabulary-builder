"""Fila da tradução das frases de contexto (RF-001 a RF-004, RN-001, RN-009).

Idempotente e sem gatilhos: serve às frases novas, às antigas e às editadas.
"""

import uuid
from datetime import datetime
from typing import Any, cast

import structlog
from sqlalchemy import ColumnElement, CursorResult, and_, exists, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Occurrence, OccurrenceTranslation, Term, TermEnrichment
from app.domain.enrichment import day_start_utc
from app.domain.exercises import MaterialStatus
from app.domain.terms import TermStatus
from app.domain.translations import MAX_FAILED_DAYS

logger = structlog.get_logger(__name__)


def eligible_sentence() -> ColumnElement[bool]:
    """RN-001: a consulta precisa fazer `join` de `Occurrence` com `Term`."""
    return and_(
        Occurrence.context_sentence.regexp_match(r"\S"),
        # `correlate`: a reserva também faz `join` com o enriquecimento.
        exists().where(TermEnrichment.term_id == Term.id).correlate(Term),
        Term.status.not_in([TermStatus.PENDING.value, TermStatus.ENRICHING.value]),
    )


async def reconcile_translations(db: AsyncSession, now: datetime) -> None:
    missing = await db.scalars(
        select(Occurrence.id)
        .join(Term, Term.id == Occurrence.term_id)
        .where(
            eligible_sentence(),
            ~exists().where(OccurrenceTranslation.occurrence_id == Occurrence.id),
        )
    )
    rows = [
        {"id": uuid.uuid7(), "occurrence_id": occurrence_id, "status": MaterialStatus.PENDING.value}
        for occurrence_id in missing
    ]
    if rows:
        await db.execute(insert(OccurrenceTranslation).on_conflict_do_nothing(), rows)
    reopened = await db.execute(
        update(OccurrenceTranslation)
        .where(
            OccurrenceTranslation.status == MaterialStatus.FAILED.value,
            OccurrenceTranslation.failed_days < MAX_FAILED_DAYS,
            OccurrenceTranslation.updated_at < day_start_utc(now),
        )
        .values(status=MaterialStatus.PENDING.value, processing_id=None)
    )
    reopened_count = int(cast(CursorResult[Any], reopened).rowcount)
    await db.commit()
    if rows or reopened_count:
        logger.info("translations_reconciled", inserted=len(rows), reopened=reopened_count)
