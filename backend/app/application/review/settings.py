"""Configurações de revisão: globais do usuário e limites do idioma (RF-017, RN-003)."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import UserSettings
from app.application.languages.profile import language_settings
from app.domain.languages import Language
from app.domain.review import ReviewSettings


async def get_global_review_settings(db: AsyncSession, user_id: uuid.UUID) -> ReviewSettings:
    """Retenção e limiares; os limites por dia ficam no padrão (só a sessão os usa)."""
    row = await db.scalar(select(UserSettings).where(UserSettings.user_id == user_id))
    if row is None:
        return ReviewSettings()
    return ReviewSettings(
        desired_retention=row.desired_retention,
        mastered_stability_days=row.mastered_stability_days,
        leech_lapses=row.leech_lapses,
    )


async def get_review_settings(
    db: AsyncSession, user_id: uuid.UUID, language: Language
) -> ReviewSettings:
    base = await get_global_review_settings(db, user_id)
    per_language = await language_settings(db, user_id, language)
    return ReviewSettings(
        desired_retention=base.desired_retention,
        new_cards_per_day=per_language.new_cards_per_day,
        reviews_per_day=per_language.reviews_per_day,
        mastered_stability_days=base.mastered_stability_days,
        leech_lapses=base.leech_lapses,
    )
