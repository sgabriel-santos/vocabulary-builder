"""Configurações de revisão do usuário, com os padrões quando não há linha salva (RF-017)."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import UserSettings
from app.domain.review import ReviewSettings


async def get_review_settings(db: AsyncSession, user_id: uuid.UUID) -> ReviewSettings:
    row = await db.scalar(select(UserSettings).where(UserSettings.user_id == user_id))
    if row is None:
        return ReviewSettings()
    return ReviewSettings(
        desired_retention=row.desired_retention,
        new_cards_per_day=row.new_cards_per_day,
        reviews_per_day=row.reviews_per_day,
        mastered_stability_days=row.mastered_stability_days,
        leech_lapses=row.leech_lapses,
    )
