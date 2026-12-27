"""Suspender e reativar um cartão (RF-003)."""

import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from app.application.review.cards import card_review_view, load_owned_card
from app.application.review.dto import CardReviewView
from app.application.review.settings import get_global_review_settings


async def set_suspended(
    db: AsyncSession,
    now: datetime,
    *,
    user_id: uuid.UUID,
    card_id: uuid.UUID,
    suspended: bool,
    tz: ZoneInfo,
) -> CardReviewView:
    """O agendamento não muda: ao reativar, um cartão já vencido aparece vencido."""
    card = await load_owned_card(db, user_id, card_id, for_update=True)
    if card.suspended != suspended:
        card.suspended = suspended
        # Invalida a nota de um cartão que estava na tela quando foi suspenso (RN-011).
        card.version += 1
    await db.commit()
    return card_review_view(card, await get_global_review_settings(db, user_id), now, tz)
