"""Registrar a nota de um cartão (RF-008, RN-007, RN-011, RN-012)."""

import time
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import structlog
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Card, GapSentence, ReviewLog
from app.application.exercises.gap import evaluate_gap, gap_spans
from app.application.exercises.view import mc_material
from app.application.progress.record import record_activity
from app.application.review.cards import (
    apply_state,
    card_language,
    card_state,
    load_owned_card,
    schedule_seed,
)
from app.application.review.dto import ReviewSessionView
from app.application.review.errors import CardStale
from app.application.review.session import (
    CardParts,
    card_parts,
    day_counters,
    get_session,
    review_candidates,
)
from app.application.review.settings import get_global_review_settings, get_review_settings
from app.domain.audio import AudioConfig
from app.domain.exercises import (
    ExerciseConfig,
    MaterialStatus,
    in_steps,
    suggest_choice,
)
from app.domain.languages import Language
from app.domain.review import (
    ExerciseType,
    Rating,
    RatingSource,
    apply_grade,
    goal_queue_ids,
)
from app.domain.time_zones import local_date
from app.ports.scheduler import Scheduler

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class GradeExercise:
    """O que o cliente apresentou e respondeu; a sugerida é sempre recalculada aqui (D13)."""

    presented: ExerciseType
    switched: bool = False
    choice_index: int | None = None
    gap_sentence_id: uuid.UUID | None = None
    parts: Sequence[str] | None = None
    hint_used: bool = False


@dataclass(frozen=True)
class _Outcome:
    suggested: Rating | None = None
    answer: dict[str, Any] | None = None
    hint_used: bool | None = None
    gap_sentence_id: uuid.UUID | None = None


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
    tz: ZoneInfo,
    audio_config: AudioConfig,
    exercise_config: ExerciseConfig,
    extend: bool = False,
    exercise: GradeExercise | None = None,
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
    # Antes de aplicar a nota; só com `extend`, para não custar nada na sessão normal.
    beyond_goal = extend and await _beyond_goal(db, user_id, card.id, language, now, tz)
    parts = await card_parts(db, card)
    front = parts.content.choice
    ex = exercise or GradeExercise(presented=ExerciseType.RECOGNITION)
    logged_type = ExerciseType.RECOGNITION if ex.switched else ex.presented
    outcome = await _evaluate(
        db, card, parts, ex, steps=in_steps(before.reps, before.scheduling.phase), now=now
    )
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

    study_day = local_date(now, tz)
    log = ReviewLog(
        id=uuid.uuid7(),
        user_id=user_id,
        card_id=card.id,
        rating=rating.value,
        rating_source=RatingSource.USER.value,
        exercise_type=logged_type.value,
        switched=ex.switched,
        suggested_rating=None if outcome.suggested is None else outcome.suggested.value,
        answer=outcome.answer,
        hint_used=outcome.hint_used,
        gap_sentence_id=outcome.gap_sentence_id,
        front_kind=None if front is None or logged_type == ExerciseType.GAP else front.kind.value,
        front_ref_id=None if front is None or logged_type == ExerciseType.GAP else front.ref_id,
        duration_ms=duration_ms,
        was_new=before.is_new,
        reviewed_at=now,
        study_day=study_day,
        state_before=before.to_snapshot(),
        state_after=after.to_snapshot(),
        card_version_after=card.version,
        beyond_goal=beyond_goal,
    )
    db.add(log)
    await record_activity(db, user_id, study_day)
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
        tz=tz,
        audio_config=audio_config,
        exercise_config=exercise_config,
        extend=extend,
    )
    return log.id, session


async def _beyond_goal(
    db: AsyncSession,
    user_id: uuid.UUID,
    card_id: uuid.UUID,
    language: Language,
    now: datetime,
    tz: ZoneInfo,
) -> bool:
    """O cartão só apareceu por causa de "Continuar revisando" (RN-005)."""
    settings = await get_review_settings(db, user_id, language)
    cards = await review_candidates(db, user_id, language)
    counters = await day_counters(db, user_id, local_date(now, tz), language)
    queue = goal_queue_ids([c for _, c in cards.values()], counters, settings, now, tz)
    return card_id not in queue


async def _evaluate(
    db: AsyncSession, card: Card, parts: CardParts, ex: GradeExercise, *, steps: bool, now: datetime
) -> _Outcome:
    """Sugerida, resposta e uso da frase; material que sumiu deixa a sugerida nula (D13)."""
    if ex.presented == ExerciseType.MULTIPLE_CHOICE and not ex.switched:
        if ex.choice_index is None:
            return _Outcome()
        material = await mc_material(
            db,
            parts.content.term,
            senses=parts.senses,
            highlighted=parts.layout.highlighted_sense,
            seed=schedule_seed(card),
        )
        if material is None:
            return _Outcome()
        options, correct = material
        return _Outcome(
            suggested=suggest_choice(ex.choice_index == correct, steps),
            answer={"choice_index": ex.choice_index, "choice_text": options[ex.choice_index]},
        )
    if ex.presented != ExerciseType.GAP or ex.gap_sentence_id is None:
        return _Outcome()

    gap = await db.scalar(
        select(GapSentence).where(
            GapSentence.id == ex.gap_sentence_id,
            GapSentence.card_id == card.id,
            GapSentence.status == MaterialStatus.READY.value,
        )
    )
    if gap is None:
        return _Outcome()
    if ex.switched or ex.parts is None:
        return _Outcome(gap_sentence_id=gap.id)

    suggested = None
    if len(ex.parts) == len(gap_spans(gap)):
        suggested = evaluate_gap(gap, parts, ex.parts, hint_used=ex.hint_used, steps=steps)[
            1
        ].suggested
    await db.execute(
        update(GapSentence)
        .where(
            GapSentence.id == gap.id,
            GapSentence.card_id == card.id,
            GapSentence.used_at.is_(None),
        )
        .values(used_at=now)
    )
    return _Outcome(
        suggested=suggested,
        answer={"parts": list(ex.parts)},
        hint_used=ex.hint_used,
        gap_sentence_id=gap.id,
    )
