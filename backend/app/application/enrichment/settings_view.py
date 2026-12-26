"""Configurações do usuário com o gasto de hoje e o custo médio (RF-017, RF-018) e o áudio."""

import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.application.enrichment.budget import avg_cost_per_term, spent_today
from app.application.enrichment.settings import (
    get_audio_settings,
    get_settings,
    update_settings,
)
from app.application.languages.errors import LanguageNotStudied
from app.application.languages.profile import (
    get_active_language,
    language_settings,
    studying_languages,
)
from app.application.review.settings import get_global_review_settings
from app.domain.enrichment import CefrLevel, validate_settings
from app.domain.languages import (
    LANGUAGES,
    Language,
    parse_language,
    validate_language_settings,
)
from app.domain.review import validate_review_settings


@dataclass(frozen=True)
class LanguageSettingsView:
    language: Language
    name: str
    cefr_level: CefrLevel
    new_cards_per_day: int
    reviews_per_day: int


@dataclass(frozen=True)
class SettingsView:
    language: LanguageSettingsView
    interests: str | None
    daily_cost_limit_usd: Decimal
    spent_today_usd: Decimal
    avg_cost_per_term_usd: Decimal | None
    desired_retention: Decimal
    mastered_stability_days: int
    leech_lapses: int
    autoplay_term: bool
    autoplay_sentence: bool
    sound_effects: bool


async def get_settings_view(db: AsyncSession, user_id: uuid.UUID, now: datetime) -> SettingsView:
    settings = await get_settings(db, user_id)
    review = await get_global_review_settings(db, user_id)
    audio = await get_audio_settings(db, user_id)
    active = await get_active_language(db, user_id)
    values = await language_settings(db, user_id, active)
    return SettingsView(
        language=LanguageSettingsView(
            language=active,
            name=LANGUAGES[active].name_pt,
            cefr_level=values.cefr_level,
            new_cards_per_day=values.new_cards_per_day,
            reviews_per_day=values.reviews_per_day,
        ),
        interests=settings.interests,
        daily_cost_limit_usd=settings.daily_cost_limit_usd,
        spent_today_usd=await spent_today(db, user_id, now),
        avg_cost_per_term_usd=await avg_cost_per_term(db, user_id, now),
        desired_retention=review.desired_retention,
        mastered_stability_days=review.mastered_stability_days,
        leech_lapses=review.leech_lapses,
        autoplay_term=audio.autoplay_term,
        autoplay_sentence=audio.autoplay_sentence,
        sound_effects=audio.sound_effects,
    )


async def save_settings(
    db: AsyncSession,
    user_id: uuid.UUID,
    now: datetime,
    *,
    language: str,
    cefr_level: str,
    new_cards_per_day: int,
    reviews_per_day: int,
    interests: str | None,
    daily_cost_limit_usd: Decimal,
    desired_retention: Decimal,
    mastered_stability_days: int,
    leech_lapses: int,
    autoplay_term: bool | None = None,
    autoplay_sentence: bool | None = None,
    sound_effects: bool | None = None,
) -> SettingsView:
    code = parse_language(language)
    validated = validate_settings(interests=interests, daily_cost_limit_usd=daily_cost_limit_usd)
    per_language = validate_language_settings(
        cefr_level=cefr_level, new_cards_per_day=new_cards_per_day, reviews_per_day=reviews_per_day
    )
    review = validate_review_settings(
        desired_retention=desired_retention,
        mastered_stability_days=mastered_stability_days,
        leech_lapses=leech_lapses,
    )
    if code not in await studying_languages(db, user_id):
        raise LanguageNotStudied(code.value)
    await update_settings(
        db,
        user_id,
        code,
        per_language,
        validated,
        review,
        now,
        autoplay_term=autoplay_term,
        autoplay_sentence=autoplay_sentence,
        sound_effects=sound_effects,
    )
    return await get_settings_view(db, user_id, now)
