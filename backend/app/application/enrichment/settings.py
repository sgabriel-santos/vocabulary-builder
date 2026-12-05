"""Configurações de IA do usuário (RF-017, RF-019): leitura com padrões e upsert."""

import uuid

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import UserSettings
from app.domain.enrichment import (
    DEFAULT_CEFR_LEVEL,
    DEFAULT_DAILY_COST_LIMIT,
    CefrLevel,
    ValidatedSettings,
)


async def get_settings(db: AsyncSession, user_id: uuid.UUID) -> ValidatedSettings:
    row = await db.scalar(select(UserSettings).where(UserSettings.user_id == user_id))
    if row is None:
        return ValidatedSettings(DEFAULT_CEFR_LEVEL, None, DEFAULT_DAILY_COST_LIMIT)
    return ValidatedSettings(CefrLevel(row.cefr_level), row.interests, row.daily_cost_limit_usd)


async def update_settings(
    db: AsyncSession, user_id: uuid.UUID, settings: ValidatedSettings
) -> ValidatedSettings:
    """Não reprocessa termos: as mudanças valem para os próximos processamentos (RN-015)."""
    values = {
        "cefr_level": settings.cefr_level.value,
        "interests": settings.interests,
        "daily_cost_limit_usd": settings.daily_cost_limit_usd,
    }
    await db.execute(
        pg_insert(UserSettings)
        .values(user_id=user_id, **values)
        .on_conflict_do_update(index_elements=["user_id"], set_=values)
    )
    await db.commit()
    return settings
