"""Configurações de IA com o gasto de hoje e o custo médio (RF-017, RF-018)."""

import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.application.enrichment.budget import avg_cost_per_term, spent_today
from app.application.enrichment.settings import get_settings, update_settings
from app.domain.enrichment import CefrLevel, validate_settings


@dataclass(frozen=True)
class SettingsView:
    cefr_level: CefrLevel
    interests: str | None
    daily_cost_limit_usd: Decimal
    spent_today_usd: Decimal
    avg_cost_per_term_usd: Decimal | None


async def get_settings_view(db: AsyncSession, user_id: uuid.UUID, now: datetime) -> SettingsView:
    settings = await get_settings(db, user_id)
    return SettingsView(
        cefr_level=settings.cefr_level,
        interests=settings.interests,
        daily_cost_limit_usd=settings.daily_cost_limit_usd,
        spent_today_usd=await spent_today(db, user_id, now),
        avg_cost_per_term_usd=await avg_cost_per_term(db, user_id, now),
    )


async def save_settings(
    db: AsyncSession,
    user_id: uuid.UUID,
    now: datetime,
    *,
    cefr_level: str,
    interests: str | None,
    daily_cost_limit_usd: Decimal,
) -> SettingsView:
    validated = validate_settings(
        cefr_level=cefr_level, interests=interests, daily_cost_limit_usd=daily_cost_limit_usd
    )
    await update_settings(db, user_id, validated)
    return await get_settings_view(db, user_id, now)
