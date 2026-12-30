import uuid
from datetime import datetime

import structlog
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import UserLanguage
from app.application.languages.errors import LanguageAlreadyStudied, LanguageNotStudied
from app.domain.enrichment import CefrLevel
from app.domain.languages import (
    DEFAULT_LANGUAGE,
    DEFAULT_LANGUAGE_CEFR,
    DEFAULT_LANGUAGE_NEW_CARDS_PER_DAY,
    DEFAULT_LANGUAGE_REVIEWS_PER_DAY,
    Language,
    LanguageSettings,
)
from app.ports.clock import Clock

logger = structlog.get_logger()


async def get_active_language(db: AsyncSession, user_id: uuid.UUID) -> Language:
    code = await db.scalar(
        select(UserLanguage.language).where(UserLanguage.user_id == user_id, UserLanguage.active)
    )
    if code is None:
        raise RuntimeError(f"User {user_id} has no active language")
    return Language(code)


async def studying_languages(db: AsyncSession, user_id: uuid.UUID) -> list[Language]:
    codes = await db.scalars(
        select(UserLanguage.language)
        .where(UserLanguage.user_id == user_id)
        .order_by(UserLanguage.created_at, UserLanguage.language)
    )
    return [Language(code) for code in codes]


async def language_settings(
    db: AsyncSession, user_id: uuid.UUID, language: Language
) -> LanguageSettings:
    row = await db.scalar(
        select(UserLanguage).where(
            UserLanguage.user_id == user_id, UserLanguage.language == language.value
        )
    )
    if row is None:
        return LanguageSettings()
    return LanguageSettings(CefrLevel(row.cefr_level), row.new_cards_per_day, row.reviews_per_day)


async def add_language(
    db: AsyncSession,
    clock: Clock,
    user_id: uuid.UUID,
    language: Language,
    cefr_level: CefrLevel,
) -> None:
    now = clock.now()
    inserted = await db.scalar(
        pg_insert(UserLanguage)
        .values(
            user_id=user_id,
            language=language.value,
            cefr_level=cefr_level.value,
            new_cards_per_day=DEFAULT_LANGUAGE_NEW_CARDS_PER_DAY,
            reviews_per_day=DEFAULT_LANGUAGE_REVIEWS_PER_DAY,
            active=False,
            created_at=now,
            updated_at=now,
        )
        .on_conflict_do_nothing()
        .returning(UserLanguage.language)
    )
    if inserted is None:
        raise LanguageAlreadyStudied(language.value)
    await _activate(db, now, user_id, language)
    await db.commit()
    logger.info("language_added", language=language.value, cefr_level=cefr_level.value)


async def switch_language(
    db: AsyncSession, clock: Clock, user_id: uuid.UUID, language: Language
) -> None:
    await _activate(db, clock.now(), user_id, language)
    await db.commit()
    logger.info("language_switched", language=language.value)


async def _activate(
    db: AsyncSession, now: datetime, user_id: uuid.UUID, language: Language
) -> None:
    # FOR UPDATE serializa trocas simultâneas do mesmo usuário (§5.1).
    rows = await db.scalars(
        select(UserLanguage.language).where(UserLanguage.user_id == user_id).with_for_update()
    )
    if language.value not in set(rows):
        raise LanguageNotStudied(language.value)
    # Dois comandos: o índice único parcial é checado linha a linha.
    await db.execute(
        update(UserLanguage)
        .where(UserLanguage.user_id == user_id, UserLanguage.active)
        .values(active=False, updated_at=now)
    )
    await db.execute(
        update(UserLanguage)
        .where(UserLanguage.user_id == user_id, UserLanguage.language == language.value)
        .values(active=True, updated_at=now)
    )


def start_first_language(
    db: AsyncSession, now: datetime, user_id: uuid.UUID, language: Language, cefr_level: CefrLevel
) -> None:
    """Idioma ativo de uma conta que ainda não tem nenhum. Não faz commit."""
    db.add(
        UserLanguage(
            user_id=user_id,
            language=language.value,
            cefr_level=cefr_level.value,
            new_cards_per_day=DEFAULT_LANGUAGE_NEW_CARDS_PER_DAY,
            reviews_per_day=DEFAULT_LANGUAGE_REVIEWS_PER_DAY,
            active=True,
            created_at=now,
            updated_at=now,
        )
    )


async def ensure_default_language(db: AsyncSession, clock: Clock, user_id: uuid.UUID) -> None:
    """Perfil mínimo de quem foi criado pela CLI (RN-005): inglês ativo, se não há nenhum idioma."""
    if await db.scalar(select(UserLanguage.language).where(UserLanguage.user_id == user_id)):
        return
    start_first_language(db, clock.now(), user_id, DEFAULT_LANGUAGE, DEFAULT_LANGUAGE_CEFR)
    await db.commit()
