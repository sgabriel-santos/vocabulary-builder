"""Configurações do usuário (IA, revisão e áudio): leitura com padrões e upsert."""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import UserLanguage, UserSettings
from app.domain.enrichment import DEFAULT_DAILY_COST_LIMIT, ValidatedSettings
from app.domain.languages import Language, LanguageSettings
from app.domain.review import ReviewSettings


async def get_settings(db: AsyncSession, user_id: uuid.UUID) -> ValidatedSettings:
    row = await db.scalar(select(UserSettings).where(UserSettings.user_id == user_id))
    if row is None:
        return ValidatedSettings(None, DEFAULT_DAILY_COST_LIMIT)
    return ValidatedSettings(row.interests, row.daily_cost_limit_usd, tuple(row.interest_topics))


@dataclass(frozen=True)
class AudioSettings:
    """Reprodução automática desligada por padrão (RF-010 da E4); efeitos sonoros, ligados."""

    autoplay_term: bool = False
    autoplay_sentence: bool = False
    sound_effects: bool = True


async def get_audio_settings(db: AsyncSession, user_id: uuid.UUID) -> AudioSettings:
    row = await db.scalar(select(UserSettings).where(UserSettings.user_id == user_id))
    if row is None:
        return AudioSettings()
    return AudioSettings(
        autoplay_term=row.autoplay_term,
        autoplay_sentence=row.autoplay_sentence,
        sound_effects=row.sound_effects,
    )


async def update_settings(
    db: AsyncSession,
    user_id: uuid.UUID,
    language: Language,
    language_values: LanguageSettings,
    interests: str | None,
    review: ReviewSettings,
    now: datetime,
    *,
    interest_topics: list[str] | None = None,
    autoplay_term: bool | None = None,
    autoplay_sentence: bool | None = None,
    sound_effects: bool | None = None,
) -> None:
    """Globais e linha do idioma na mesma transação (§4.2).

    Não reprocessa termos nem altera cartões: valem dali em diante (RN-015 da E2 e da E3).

    Temas ou opção de áudio `None` mantêm o valor salvo (ou o padrão, na primeira gravação).
    O limite diário só muda pela CLI (RN-009).
    """
    values: dict[str, object] = {
        "interests": interests,
        "desired_retention": review.desired_retention,
        "mastered_stability_days": review.mastered_stability_days,
        "leech_lapses": review.leech_lapses,
        # O upsert não dispara o onupdate do modelo.
        "updated_at": now,
    }
    if interest_topics is not None:
        values["interest_topics"] = interest_topics
    if autoplay_term is not None:
        values["autoplay_term"] = autoplay_term
    if autoplay_sentence is not None:
        values["autoplay_sentence"] = autoplay_sentence
    if sound_effects is not None:
        values["sound_effects"] = sound_effects
    await db.execute(
        update(UserLanguage)
        .where(UserLanguage.user_id == user_id, UserLanguage.language == language.value)
        .values(
            cefr_level=language_values.cefr_level.value,
            new_cards_per_day=language_values.new_cards_per_day,
            reviews_per_day=language_values.reviews_per_day,
            updated_at=now,
        )
    )
    await db.execute(
        pg_insert(UserSettings)
        .values(user_id=user_id, **values)
        .on_conflict_do_update(index_elements=["user_id"], set_=values)
    )
    await db.commit()


async def update_interests(
    db: AsyncSession, user_id: uuid.UUID, now: datetime, *, topics: list[str], text: str | None
) -> None:
    values = {"interests": text, "interest_topics": topics, "updated_at": now}
    await db.execute(
        pg_insert(UserSettings)
        .values(user_id=user_id, **values)
        .on_conflict_do_update(index_elements=["user_id"], set_=values)
    )
    await db.commit()
