"""Geração de um áudio da fila: reserva, chamada ao TTS, custo e gravação (blueprint §6.2 a §6.4).

A chamada ao TTS roda sem transação aberta. O resultado só é gravado se o clip ainda existir
com o mesmo `processing_id`; senão o arquivo recém-gravado é apagado.
"""

import asyncio
import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

import structlog
from sqlalchemy import func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import AudioClip, ProviderCallLog, UserSettings
from app.adapters.db.models.provider_call_log import ERROR_MESSAGE_MAX
from app.application.audio.usage import free_tier_reached, month_characters
from app.application.session import SessionFactory
from app.domain.audio import (
    MAX_AUDIO_ATTEMPTS,
    AudioConfig,
    AudioStatus,
    month_start_utc,
    storage_key,
    tts_cost,
)
from app.domain.enrichment import DEFAULT_DAILY_COST_LIMIT, ProviderOperation, day_start_utc
from app.ports.audio_storage import AudioStorage
from app.ports.clock import Clock
from app.ports.tts import TTSConfigError, TTSError, TTSProvider, TTSResult, TTSTransientError

logger = structlog.get_logger(__name__)


class SynthesisOutcome(StrEnum):
    READY = "ready"
    FAILED = "failed"
    CONFIG_ERROR = "config_error"
    UNEXPECTED_ERROR = "unexpected_error"
    DISCARDED = "discarded"


# Desfechos que pausam a fila de áudio. O erro inesperado também pausa: se ele vier depois
# da chamada (ex.: disco sem permissão), retentar na hora pagaria a síntese de novo a cada volta.
PAUSING_OUTCOMES = frozenset({SynthesisOutcome.CONFIG_ERROR, SynthesisOutcome.UNEXPECTED_ERROR})


@dataclass(frozen=True)
class ClaimedAudio:
    clip_id: uuid.UUID
    user_id: uuid.UUID
    processing_id: uuid.UUID
    text: str
    voice: str
    attempts: int


# Mês (início em UTC) em que `audio_free_tier_reached` já foi registrado. Um worker por processo.
_free_tier_logged_for: datetime | None = None


# --- Reserva (RN-004, RN-005, trava mensal) ---


async def claim_next_audio(
    db: AsyncSession, now: datetime, config: AudioConfig
) -> ClaimedAudio | None:
    """Reserva o próximo clip da fila, pulando usuários com o limite do dia atingido."""
    global _free_tier_logged_for
    if await free_tier_reached(db, now, config):
        month = month_start_utc(now)
        if _free_tier_logged_for != month:
            _free_tier_logged_for = month
            logger.warning("audio_free_tier_reached", limit=config.free_chars_per_month)
        await db.commit()  # nada a gravar; só encerra a transação
        return None

    spent_today = (
        select(func.coalesce(func.sum(ProviderCallLog.estimated_cost_usd), 0))
        .where(
            ProviderCallLog.user_id == AudioClip.user_id,
            ProviderCallLog.created_at >= day_start_utc(now),
        )
        .correlate(AudioClip)
        .scalar_subquery()
    )
    daily_limit = func.coalesce(UserSettings.daily_cost_limit_usd, DEFAULT_DAILY_COST_LIMIT)
    clip = await db.scalar(
        select(AudioClip)
        .outerjoin(UserSettings, UserSettings.user_id == AudioClip.user_id)
        .where(AudioClip.status == AudioStatus.PENDING, spent_today < daily_limit)
        .order_by(AudioClip.queued_at, AudioClip.id)
        .limit(1)
        .with_for_update(of=AudioClip, skip_locked=True)
    )
    if clip is None:
        await db.commit()  # nada a gravar; só encerra a transação
        return None

    processing_id = uuid.uuid7()
    clip.status = AudioStatus.GENERATING
    clip.processing_id = processing_id
    claimed = ClaimedAudio(
        clip.id, clip.user_id, processing_id, clip.text, clip.voice, clip.attempts
    )
    await db.commit()
    return claimed


async def reset_interrupted_audio(db: AsyncSession) -> int:
    """Clips que ficaram `generating` numa queda voltam para a fila na mesma posição."""
    result = await db.execute(
        update(AudioClip)
        .where(AudioClip.status == AudioStatus.GENERATING)
        .values(status=AudioStatus.PENDING, processing_id=None)
        .returning(AudioClip.id)
    )
    count = len(result.all())
    await db.commit()
    return count


# --- Geração (RN-006, RN-007, RN-008) ---


async def run_synthesis(
    db: AsyncSession,
    claimed: ClaimedAudio,
    tts: TTSProvider,
    storage: AudioStorage,
    clock: Clock,
    config: AudioConfig,
) -> SynthesisOutcome:
    attempts = claimed.attempts
    while True:
        try:
            result = await tts.synthesize(claimed.text, claimed.voice)
        except TTSTransientError as error:
            await log_tts_call(db, claimed, tts, clock, error)
            attempts += 1
            if attempts >= MAX_AUDIO_ATTEMPTS:
                await update_current(
                    db,
                    claimed,
                    status=AudioStatus.FAILED,
                    attempts=attempts,
                    last_error_code=error.code,
                    processing_id=None,
                )
                await db.commit()
                logger.warning("audio_failed", clip_id=str(claimed.clip_id), error_code=error.code)
                return SynthesisOutcome.FAILED
            await update_current(db, claimed, attempts=attempts)
            await db.commit()
            await asyncio.sleep(config.retry_base_seconds * 2 ** (attempts - 1))
            continue
        except TTSConfigError as error:
            await log_tts_call(db, claimed, tts, clock, error)
            await update_current(
                db,
                claimed,
                status=AudioStatus.PENDING,
                processing_id=None,
                last_error_code=error.code,
            )
            await db.commit()
            logger.error(
                "audio_config_error",
                clip_id=str(claimed.clip_id),
                error_code=error.code,
                error_message=error.message,
            )
            return SynthesisOutcome.CONFIG_ERROR
        return await store_result(db, claimed, tts, storage, clock, config, result)


async def store_result(
    db: AsyncSession,
    claimed: ClaimedAudio,
    tts: TTSProvider,
    storage: AudioStorage,
    clock: Clock,
    config: AudioConfig,
    result: TTSResult,
) -> SynthesisOutcome:
    now = clock.now()
    month_before = await month_characters(db, now)
    cost = tts_cost(
        result.characters, month_before, config.free_chars_per_month, config.usd_per_mchar
    )
    await log_tts_call(db, claimed, tts, clock, result, cost=cost)

    key = storage_key(claimed.user_id, claimed.clip_id)
    await storage.save(key, result.audio)
    updated = await update_current(
        db,
        claimed,
        status=AudioStatus.READY,
        ready_at=now,
        size_bytes=len(result.audio),
        mime_type=result.mime_type,
        processing_id=None,
        last_error_code=None,
    )
    await db.commit()
    if not updated:
        # Só apaga o arquivo se o clip sumiu (reconciliação). Se ele existe com outro
        # `processing_id`, outra reserva grava a mesma chave (worker reiniciado durante a
        # síntese da API).
        still_exists = await db.scalar(select(AudioClip.id).where(AudioClip.id == claimed.clip_id))
        await db.commit()
        if still_exists is None:
            await storage.delete(key)
        logger.info("audio_result_discarded", clip_id=str(claimed.clip_id))
        return SynthesisOutcome.DISCARDED
    logger.info(
        "audio_generated",
        clip_id=str(claimed.clip_id),
        characters=result.characters,
        cost_usd=f"{cost:f}",
        latency_ms=result.latency_ms,
    )
    return SynthesisOutcome.READY


async def update_current(db: AsyncSession, claimed: ClaimedAudio, **values: Any) -> bool:
    """Atualiza o clip só se ele ainda for deste processamento."""
    result = await db.execute(
        update(AudioClip)
        .where(AudioClip.id == claimed.clip_id, AudioClip.processing_id == claimed.processing_id)
        .values(**values)
        .returning(AudioClip.id)
    )
    return result.first() is not None


async def log_tts_call(
    db: AsyncSession,
    claimed: ClaimedAudio,
    tts: TTSProvider,
    clock: Clock,
    outcome: TTSResult | TTSError,
    *,
    cost: Decimal = Decimal(0),
) -> None:
    """Grava a chamada numa transação própria: o gasto conta seja qual for o desfecho.

    Sem `term_id` (o áudio pode servir a vários termos) e sem `processing_outcome`, o que
    deixa o áudio fora do custo médio por termo.
    """
    error = outcome if isinstance(outcome, TTSError) else None
    characters = outcome.characters if isinstance(outcome, TTSResult) else None
    await db.execute(
        insert(ProviderCallLog).values(
            id=uuid.uuid7(),
            user_id=claimed.user_id,
            term_id=None,
            processing_id=claimed.processing_id,
            provider=tts.provider,
            model=claimed.voice,
            operation=ProviderOperation.SYNTHESIZE_SPEECH,
            input_characters=characters,
            latency_ms=outcome.latency_ms,
            estimated_cost_usd=cost,
            success=error is None,
            error_code=error.code if error else None,
            error_message=error.message[:ERROR_MESSAGE_MAX] if error else None,
            created_at=clock.now(),
        )
    )
    await db.commit()


# --- Unidade de trabalho do worker ---


async def process_next_audio(
    session_factory: SessionFactory,
    tts: TTSProvider,
    storage: AudioStorage,
    clock: Clock,
    config: AudioConfig,
) -> SynthesisOutcome | None:
    """Gera o próximo áudio da fila. `None` quando não há clip disponível."""
    async with session_factory() as db:
        claimed = await claim_next_audio(db, clock.now(), config)
        if claimed is None:
            return None
        try:
            return await run_synthesis(db, claimed, tts, storage, clock, config)
        except Exception:
            logger.exception("audio_unexpected_error", clip_id=str(claimed.clip_id))
            await db.rollback()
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
    return SynthesisOutcome.UNEXPECTED_ERROR
