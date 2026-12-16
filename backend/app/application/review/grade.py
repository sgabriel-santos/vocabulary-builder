"""Registrar a nota de um cartão (RF-008, RN-007, RN-011, RN-012)."""

import time
import uuid
from datetime import datetime

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import ReviewLog
from app.application.review.cards import (
    apply_state,
    card_language,
    card_state,
    load_owned_card,
    schedule_seed,
)
from app.application.review.dto import ReviewSessionView
from app.application.review.errors import CardStale
from app.application.review.session import get_session, load_card_content
from app.application.review.settings import get_global_review_settings
from app.domain.audio import AudioConfig
from app.domain.exercises import ExerciseConfig
from app.domain.review import ExerciseType, Rating, RatingSource, apply_grade
from app.ports.scheduler import Scheduler

logger = structlog.get_logger(__name__)


async def grade_card(
    db: AsyncSession,
    scheduler: Scheduler,
    now: datetime,
    *,
    user_id: uuid.UUID,
    card_id: uuid.UUID,
    rating: Rating,
    duration_ms: int,
    version: int,
    audio_config: AudioConfig,
    exercise_config: ExerciseConfig,
    extend: bool = False,
) -> tuple[uuid.UUID, ReviewSessionView]:
    """Grava a nota e devolve a sessão recalculada, já com o próximo cartão."""
    started = time.perf_counter()
    card = await load_owned_card(db, user_id, card_id, for_update=True)
    # Suspender também muda a versão; a checagem explícita cobre o cliente com versão nova.
    if card.version != version or card.suspended:
        raise CardStale

    language = await card_language(db, card)
    settings = await get_global_review_settings(db, user_id)
    before = card_state(card)
    front = (await load_card_content(db, card)).choice
    scheduled = scheduler.review(
        before.scheduling,
        rating,
        now,
        desired_retention=float(settings.desired_retention),
        seed=schedule_seed(card),
    )
    after = apply_grade(before, rating, scheduled)
    apply_state(card, after)
    card.version += 1

    log = ReviewLog(
        id=uuid.uuid7(),
        user_id=user_id,
        card_id=card.id,
        rating=rating.value,
        rating_source=RatingSource.USER.value,
        exercise_type=ExerciseType.RECOGNITION.value,
        front_kind=None if front is None else front.kind.value,
        front_ref_id=None if front is None else front.ref_id,
        duration_ms=duration_ms,
        was_new=before.is_new,
        reviewed_at=now,
        state_before=before.to_snapshot(),
        state_after=after.to_snapshot(),
        card_version_after=card.version,
    )
    db.add(log)
    await db.commit()

    logger.info(
        "review_graded",
        card_id=str(card.id),
        rating=rating.value,
        server_ms=round((time.perf_counter() - started) * 1000),
    )
    session = await get_session(
        db,
        scheduler,
        now,
        user_id=user_id,
        language=language,
        audio_config=audio_config,
        exercise_config=exercise_config,
        extend=extend,
    )
    return log.id, session
