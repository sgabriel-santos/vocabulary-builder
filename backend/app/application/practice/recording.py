"""Gravação da leitura do usuário: upload, troca e entrega (RF-012, RF-013, RN-012, RN-016)."""

import uuid
from pathlib import Path

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import PracticeAttempt, PracticeRound
from app.application.practice.dto import RecordingView
from app.application.practice.errors import PracticeAttemptNotFound, RecordingNotFound
from app.domain.practice import (
    RecordingUnsupported,
    matches_signature,
    parse_recording_mime,
    recording_key,
)
from app.ports.audio_storage import AudioStorage
from app.ports.clock import Clock

logger = structlog.get_logger(__name__)


async def save_recording(
    db: AsyncSession,
    storage: AudioStorage,
    clock: Clock,
    *,
    user_id: uuid.UUID,
    attempt_id: uuid.UUID,
    content_type: str | None,
    data: bytes,
) -> RecordingView:
    """Grava o arquivo novo e troca a gravação da tentativa; a anterior é apagada depois.

    O limite de tamanho fica com quem lê o corpo (413 sem guardar tudo na memória).
    """
    mime = parse_recording_mime(content_type)
    if not data or not matches_signature(mime, data):
        raise RecordingUnsupported(mime.value)
    # FOR UPDATE: regravações simultâneas e a exclusão da rodada esperam esta terminar.
    attempt = await db.scalar(
        select(PracticeAttempt)
        .join(PracticeRound, PracticeRound.id == PracticeAttempt.round_id)
        .where(PracticeAttempt.id == attempt_id, PracticeRound.user_id == user_id)
        .with_for_update(of=PracticeAttempt)
        .execution_options(populate_existing=True)
    )
    if attempt is None:
        raise PracticeAttemptNotFound
    old_key = (
        recording_key(user_id, attempt.recording_id, attempt.recording_mime_type)
        if attempt.recording_id is not None and attempt.recording_mime_type is not None
        else None
    )
    new_id = uuid.uuid7()
    key = recording_key(user_id, new_id, mime)
    recorded_at = clock.now()
    await storage.save(key, data)
    try:
        attempt.recording_id = new_id
        attempt.recording_mime_type = mime.value
        attempt.recording_size_bytes = len(data)
        attempt.recorded_at = recorded_at
        await db.commit()
    except Exception:
        await db.rollback()
        await storage.delete(key)
        raise
    logger.info(
        "practice_recording_saved",
        attempt_id=str(attempt_id),
        size_bytes=len(data),
        mime_type=mime.value,
    )
    if old_key is not None:
        try:
            await storage.delete(old_key)
        except Exception:
            logger.exception("practice_recording_delete_failed", attempt_id=str(attempt_id))
    return RecordingView(new_id, mime.value, recorded_at)


async def recording_file(
    db: AsyncSession, storage: AudioStorage, *, user_id: uuid.UUID, recording_id: uuid.UUID
) -> tuple[Path, str]:
    """Caminho e tipo da gravação do dono; arquivo ausente é 404 (não há como regerar)."""
    mime = await db.scalar(
        select(PracticeAttempt.recording_mime_type)
        .join(PracticeRound, PracticeRound.id == PracticeAttempt.round_id)
        .where(PracticeAttempt.recording_id == recording_id, PracticeRound.user_id == user_id)
    )
    if mime is None:
        raise RecordingNotFound
    path = storage.file_path(recording_key(user_id, recording_id, mime))
    if path is None:
        raise RecordingNotFound
    return path, mime
