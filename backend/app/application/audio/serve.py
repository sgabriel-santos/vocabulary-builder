"""Arquivo de um áudio pronto, restrito ao dono (RN-008, RN-009)."""

import uuid
from datetime import datetime
from pathlib import Path

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import AudioClip
from app.application.audio.errors import AudioNotFound
from app.domain.audio import AudioStatus, storage_key
from app.ports.audio_storage import AudioStorage


async def audio_file(
    db: AsyncSession,
    storage: AudioStorage,
    *,
    user_id: uuid.UUID,
    clip_id: uuid.UUID,
    now: datetime,
) -> Path:
    status = await db.scalar(
        select(AudioClip.status).where(AudioClip.id == clip_id, AudioClip.user_id == user_id)
    )
    if status != AudioStatus.READY:
        raise AudioNotFound
    path = storage.file_path(storage_key(user_id, clip_id))
    if path is None:
        # Arquivo sumiu do disco: volta para a fila e é regerado.
        await db.execute(
            update(AudioClip)
            .where(AudioClip.id == clip_id, AudioClip.status == AudioStatus.READY)
            .values(status=AudioStatus.PENDING, queued_at=now, attempts=0, processing_id=None)
        )
        await db.commit()
        raise AudioNotFound
    return path
