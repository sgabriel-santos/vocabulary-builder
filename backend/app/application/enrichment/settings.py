"""Configurações do usuário (IA, revisão e áudio): leitura com padrões e upsert."""

import uuid
from dataclasses import dataclass
from datetime import datetime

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
from app.domain.review import ReviewSettings


async def get_settings(db: AsyncSession, user_id: uuid.UUID) -> ValidatedSettings:
    row = await db.scalar(select(UserSettings).where(UserSettings.user_id == user_id))
    if row is None:
        return ValidatedSettings(DEFAULT_CEFR_LEVEL, None, DEFAULT_DAILY_COST_LIMIT)
    return ValidatedSettings(CefrLevel(row.cefr_level), row.interests, row.daily_cost_limit_usd)


@dataclass(frozen=True)
class AutoplaySettings:
    """RF-010 da E4: desligadas por padrão."""

    term: bool = False
    sentence: bool = False


async def get_autoplay_settings(db: AsyncSession, user_id: uuid.UUID) -> AutoplaySettings:
    row = await db.scalar(select(UserSettings).where(UserSettings.user_id == user_id))
    if row is None:
        return AutoplaySettings()
    return AutoplaySettings(term=row.autoplay_term, sentence=row.autoplay_sentence)


async def update_settings(
    db: AsyncSession,
    user_id: uuid.UUID,
    settings: ValidatedSettings,
    review: ReviewSettings,
    now: datetime,
    *,
    autoplay_term: bool | None = None,
    autoplay_sentence: bool | None = None,
) -> None:
    """Não reprocessa termos nem altera cartões: valem dali em diante (RN-015 da E2 e da E3).

    Autoplay `None` mantém o valor salvo (ou o padrão, na primeira gravação).
    """
    values: dict[str, object] = {
        "cefr_level": settings.cefr_level.value,
        "interests": settings.interests,
        "daily_cost_limit_usd": settings.daily_cost_limit_usd,
        "desired_retention": review.desired_retention,
        "new_cards_per_day": review.new_cards_per_day,
        "reviews_per_day": review.reviews_per_day,
        "mastered_stability_days": review.mastered_stability_days,
        "leech_lapses": review.leech_lapses,
        # O upsert não dispara o onupdate do modelo.
        "updated_at": now,
    }
    if autoplay_term is not None:
        values["autoplay_term"] = autoplay_term
    if autoplay_sentence is not None:
        values["autoplay_sentence"] = autoplay_sentence
    await db.execute(
        pg_insert(UserSettings)
        .values(user_id=user_id, **values)
        .on_conflict_do_update(index_elements=["user_id"], set_=values)
    )
    await db.commit()
