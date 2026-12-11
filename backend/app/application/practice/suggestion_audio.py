"""Áudio da versão sugerida, sintetizado na própria requisição do envio (RN-011, blueprint §6.4).

Usa a mesma fila da E4: o clip é reservado com a guarda do worker (`SKIP LOCKED` e
`processing_id`). Quando a síntese não acontece aqui (trava mensal, limite do dia, falha), o
clip fica `pending` e o worker o gera na sua vez. Nunca levanta: o envio já foi gravado.
"""

import uuid

import structlog
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import AudioClip
from app.application.audio.lookup import AudioRef, audio_refs
from app.application.audio.process import (
    ClaimedAudio,
    SynthesisOutcome,
    log_tts_call,
    store_result,
    update_current,
)
from app.application.audio.usage import free_tier_reached
from app.application.enrichment.budget import limit_reached
from app.application.session import SessionFactory
from app.domain.audio import (
    MAX_AUDIO_ATTEMPTS,
    AudioConfig,
    AudioStatus,
    AudioUiStatus,
    normalize_audio_text,
    text_hash,
    ui_status,
    voice_for,
)
from app.domain.languages import Language
from app.ports.audio_storage import AudioStorage
from app.ports.clock import Clock
from app.ports.tts import TTSError, TTSProvider, TTSTransientError

logger = structlog.get_logger(__name__)


async def ensure_suggestion_audio(
    session_factory: SessionFactory,
    tts: TTSProvider,
    storage: AudioStorage,
    clock: Clock,
    config: AudioConfig,
    *,
    user_id: uuid.UUID,
    language: Language,
    text: str,
) -> AudioRef:
    normalized = normalize_audio_text(text)
    voice = voice_for(config, language)
    if voice is None:
        return AudioRef(AudioUiStatus.FAILED, None)
    if normalized is None:
        return AudioRef(AudioUiStatus.GENERATING, None)
    claimed: ClaimedAudio | None = None
    async with session_factory() as db:
        try:
            claim = await _claim(db, user_id, voice, normalized, clock, config)
            if isinstance(claim, AudioRef):
                _log(claim.clip_id, "not_claimed", claim.status)
                return claim
            claimed = claim
            ref = await _synthesize(db, claimed, tts, storage, clock, config)
            _log(ref.clip_id, "synthesized", ref.status)
            return ref
        except Exception:
            logger.exception(
                "practice_suggestion_audio",
                clip_id=str(claimed.clip_id) if claimed else None,
                outcome="unexpected_error",
            )
            await db.rollback()
    if claimed is None:
        return AudioRef(AudioUiStatus.GENERATING, None)
    # Sessão nova: a anterior pode ter ficado inutilizável pelo erro.
    async with session_factory() as db:
        await update_current(
            db,
            claimed,
            status=AudioStatus.PENDING,
            processing_id=None,
            last_error_code="unexpected_error",
        )
        await db.commit()
    return AudioRef(AudioUiStatus.GENERATING, claimed.clip_id)


async def _claim(
    db: AsyncSession, user_id: uuid.UUID, voice: str, text: str, clock: Clock, config: AudioConfig
) -> ClaimedAudio | AudioRef:
    """Reserva o clip do texto para esta requisição, ou devolve o estado atual dele."""
    now = clock.now()
    hash_ = text_hash(text)
    await db.execute(
        insert(AudioClip)
        .values(
            id=uuid.uuid7(),
            user_id=user_id,
            voice=voice,
            text=text,
            text_hash=hash_,
            status=AudioStatus.PENDING.value,
            attempts=0,
            queued_at=now,
        )
        .on_conflict_do_nothing()
    )
    clip = await db.scalar(
        select(AudioClip)
        .where(
            AudioClip.user_id == user_id,
            AudioClip.voice == voice,
            AudioClip.text_hash == hash_,
        )
        .with_for_update(skip_locked=True)
        .execution_options(populate_existing=True)
    )
    if clip is None:
        # Travado pelo worker, que está gerando o mesmo texto agora.
        await db.commit()
        refs = await audio_refs(db, user_id=user_id, voice=voice, texts=[text])
        await db.commit()
        return refs[text]
    if clip.status != AudioStatus.PENDING:
        ref = AudioRef(ui_status(AudioStatus(clip.status)), clip.id)
        await db.commit()
        return ref
    if await free_tier_reached(db, now, config) or await limit_reached(db, user_id, now):
        clip_id = clip.id
        await db.commit()
        return AudioRef(AudioUiStatus.GENERATING, clip_id)

    processing_id = uuid.uuid7()
    clip.status = AudioStatus.GENERATING
    clip.processing_id = processing_id
    claimed = ClaimedAudio(
        clip.id, clip.user_id, processing_id, clip.text, clip.voice, clip.attempts
    )
    await db.commit()
    return claimed


async def _synthesize(
    db: AsyncSession,
    claimed: ClaimedAudio,
    tts: TTSProvider,
    storage: AudioStorage,
    clock: Clock,
    config: AudioConfig,
) -> AudioRef:
    """Uma única chamada: o usuário está esperando; as retentativas ficam com o worker."""
    try:
        result = await tts.synthesize(claimed.text, claimed.voice)
    except TTSError as error:
        await log_tts_call(db, claimed, tts, clock, error)
        # Erro de configuração não gasta tentativa, como no worker.
        attempts = claimed.attempts + (1 if isinstance(error, TTSTransientError) else 0)
        status = AudioStatus.FAILED if attempts >= MAX_AUDIO_ATTEMPTS else AudioStatus.PENDING
        await update_current(
            db,
            claimed,
            status=status,
            attempts=attempts,
            processing_id=None,
            last_error_code=error.code,
        )
        await db.commit()
        return AudioRef(ui_status(status), claimed.clip_id)
    outcome = await store_result(db, claimed, tts, storage, clock, config, result)
    ready = outcome == SynthesisOutcome.READY
    return AudioRef(AudioUiStatus.READY if ready else AudioUiStatus.GENERATING, claimed.clip_id)


def _log(clip_id: uuid.UUID | None, outcome: str, status: AudioUiStatus) -> None:
    logger.info(
        "practice_suggestion_audio",
        clip_id=str(clip_id) if clip_id else None,
        outcome=outcome,
        status=status.value,
    )
