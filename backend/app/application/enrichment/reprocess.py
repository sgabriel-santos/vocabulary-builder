"""Reprocessamento manual de um termo e de todos os que falharam (RF-004, RF-005)."""

import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Term
from app.application.enrichment.budget import budget_status
from app.application.enrichment.errors import DailyLimitReached, TermProcessing
from app.application.enrichment.triggers import request_processing
from app.application.terms.dto import TermDetail
from app.application.terms.get_term import get_term
from app.application.terms.ownership import get_owned_term
from app.domain.audio import AudioConfig
from app.domain.enrichment import TriggerReason
from app.domain.languages import Language
from app.domain.terms import TermStatus
from app.ports.clock import Clock


async def _ensure_budget(db: AsyncSession, user_id: uuid.UUID, now: datetime) -> None:
    """Pedidos manuais são recusados com o limite do dia atingido (RN-014)."""
    budget = await budget_status(db, user_id, now)
    if budget.reached:
        raise DailyLimitReached(budget.spent, budget.limit)


async def reprocess_term(
    db: AsyncSession,
    clock: Clock,
    *,
    user_id: uuid.UUID,
    term_id: uuid.UUID,
    tz: ZoneInfo,
    audio_config: AudioConfig,
) -> TermDetail:
    """A confirmação quando há edições manuais é feita pelo cliente."""
    term = await get_owned_term(db, user_id, term_id, for_update=True)
    if term.status in (TermStatus.PENDING, TermStatus.ENRICHING):
        raise TermProcessing
    now = clock.now()
    await _ensure_budget(db, user_id, now)
    await request_processing(db, term, TriggerReason.MANUAL, now)
    await db.commit()
    return await get_term(
        db, user_id=user_id, term_id=term_id, now=now, tz=tz, audio_config=audio_config
    )


async def reprocess_failed(
    db: AsyncSession, clock: Clock, *, user_id: uuid.UUID, language: Language
) -> int:
    now = clock.now()
    await _ensure_budget(db, user_id, now)
    result = await db.execute(
        update(Term)
        .where(
            Term.user_id == user_id,
            Term.language == language,
            Term.status == TermStatus.FAILED,
        )
        .values(status=TermStatus.PENDING, queued_at=now)
        .returning(Term.id)
    )
    requeued = len(result.all())
    await db.commit()
    return requeued
