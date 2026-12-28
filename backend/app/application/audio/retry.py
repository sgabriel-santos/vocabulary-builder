""" "Gerar áudio de novo" (RF-004)."""

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import AudioClip
from app.application.audio.errors import AudioNotFailed, AudioNotFound
from app.application.audio.lookup import AudioRef
from app.application.enrichment.budget import ensure_budget
from app.domain.audio import AudioStatus, AudioUiStatus


async def retry_audio(
    db: AsyncSession, *, user_id: uuid.UUID, clip_id: uuid.UUID, now: datetime
) -> AudioRef:
    clip = await db.scalar(
        select(AudioClip)
        .where(AudioClip.id == clip_id, AudioClip.user_id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if clip is None:
        raise AudioNotFound
    if clip.status != AudioStatus.FAILED:
        raise AudioNotFailed
    await ensure_budget(db, user_id, now)
    clip.status = AudioStatus.PENDING.value
    clip.attempts = 0
    clip.last_error_code = None
    clip.queued_at = now
    await db.commit()
    return AudioRef(AudioUiStatus.GENERATING, clip.id)
