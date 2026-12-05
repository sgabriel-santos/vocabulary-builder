"""Gatilhos que (re)colocam um termo na fila de enriquecimento (RF-003, RN-010, RN-011, RN-013)."""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Term, TermEnrichment
from app.domain.enrichment import TriggerEffect, TriggerReason, trigger_effect
from app.domain.terms import TermStatus


async def request_processing(
    db: AsyncSession, term: Term, reason: TriggerReason, now: datetime
) -> TriggerEffect:
    """Aplica o efeito do gatilho no termo, que o chamador já travou (`FOR UPDATE`)."""
    edited = await db.scalar(
        select(TermEnrichment.edited_by_user).where(TermEnrichment.term_id == term.id)
    )
    effect = trigger_effect(TermStatus(term.status), bool(edited), reason)
    match effect:
        case TriggerEffect.ENQUEUE:
            term.status = TermStatus.PENDING
            term.queued_at = now
        case TriggerEffect.FLAG_REPROCESS_REQUESTED:
            term.reprocess_requested = True
        case TriggerEffect.FLAG_NEW_CONTEXT:
            term.new_context_pending = True
        case TriggerEffect.NONE:
            pass
    return effect
