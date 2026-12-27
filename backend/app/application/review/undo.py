"""Desfazer a última nota de um cartão (RF-009)."""

import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import GapSentence, ReviewLog
from app.application.progress.record import release_activity
from app.application.review.cards import apply_state, card_language, load_owned_card
from app.application.review.dto import ReviewSessionView
from app.application.review.errors import ReviewNotFound, UndoUnavailable
from app.application.review.session import get_session
from app.domain.audio import AudioConfig
from app.domain.exercises import ExerciseConfig
from app.domain.review import CardState
from app.ports.scheduler import Scheduler


async def undo_review(
    db: AsyncSession,
    scheduler: Scheduler,
    now: datetime,
    *,
    user_id: uuid.UUID,
    review_id: uuid.UUID,
    tz: ZoneInfo,
    audio_config: AudioConfig,
    exercise_config: ExerciseConfig,
    extend: bool = False,
) -> ReviewSessionView:
    """Restaura o estado anterior, apaga o log e devolve a sessão com este cartão na frente."""
    log = await db.scalar(
        select(ReviewLog).where(ReviewLog.id == review_id, ReviewLog.user_id == user_id)
    )
    if log is None:
        raise ReviewNotFound
    card = await load_owned_card(db, user_id, log.card_id, for_update=True)
    latest_id = await db.scalar(
        select(ReviewLog.id)
        .where(ReviewLog.card_id == card.id)
        .order_by(ReviewLog.reviewed_at.desc(), ReviewLog.id.desc())
        .limit(1)
    )
    if latest_id != log.id or card.version != log.card_version_after:
        raise UndoUnavailable

    language = await card_language(db, card)
    apply_state(card, CardState.from_snapshot(log.state_before))
    card.version += 1
    if log.gap_sentence_id is not None and not log.switched:
        await db.execute(
            update(GapSentence)
            .where(
                GapSentence.id == log.gap_sentence_id,
                GapSentence.card_id == card.id,
                # Só a frase que esta nota marcou (mesmo instante): uma já usada antes fica usada.
                GapSentence.used_at == log.reviewed_at,
            )
            .values(used_at=None)
        )
    await db.delete(log)
    # O dia do log, não o de agora: uma nota das 23:59 desfeita às 00:01 libera o dia anterior.
    await release_activity(db, user_id, log.study_day)
    await db.commit()
    return await get_session(
        db,
        scheduler,
        now,
        user_id=user_id,
        language=language,
        tz=tz,
        audio_config=audio_config,
        exercise_config=exercise_config,
        extend=extend,
        force_card_id=card.id,
    )
