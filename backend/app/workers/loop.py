"""Laço único do worker: enriquecimento, traduções, material dos exercícios e áudio.

A ordem das filas é a prioridade (RN-006 da tradução; RN-005 e RN-012).
"""

import asyncio
import contextlib
import time
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

import structlog

from app.application.audio.process import (
    PAUSING_OUTCOMES,
    process_next_audio,
    reset_interrupted_audio,
)
from app.application.audio.reconcile import reconcile_audio
from app.application.enrichment.process import ProcessingConfig
from app.application.exercises.process import process_next_material, reset_interrupted_material
from app.application.exercises.reconcile import reconcile_material
from app.application.session import SessionFactory
from app.application.translations.process import (
    TRANSLATION_CONFIG_PAUSE_SECONDS,
    TranslationOutcome,
    process_next_translation,
    reset_interrupted_translations,
)
from app.application.translations.reconcile import reconcile_translations
from app.domain.audio import AudioConfig
from app.domain.exercises import ExerciseConfig
from app.ports.audio_storage import AudioStorage
from app.ports.clock import Clock
from app.ports.llm import LLMProvider
from app.ports.tts import TTSProvider
from app.workers.enrichment import process_next, reset_interrupted

logger = structlog.get_logger(__name__)

# Bem abaixo dos 60 s tolerados pelo healthcheck do compose.
HEARTBEAT_SECONDS = 10.0


async def _heartbeat(path: Path, interval: float) -> None:
    # Prova que o processo e o event loop estão vivos, mesmo durante uma chamada longa.
    while True:
        await asyncio.to_thread(path.touch)
        await asyncio.sleep(interval)


async def _reconcile(
    session_factory: SessionFactory,
    storage: AudioStorage,
    config: AudioConfig,
    exercise_config: ExerciseConfig,
    now: datetime,
) -> None:
    async with session_factory() as db:
        await reconcile_translations(db, now)
    async with session_factory() as db:
        await reconcile_material(db, exercise_config, now)
    async with session_factory() as db:
        keys = await reconcile_audio(db, config, now)
    for key in keys:
        try:
            await storage.delete(key)
        except Exception:
            # Arquivo órfão é inofensivo; a linha já foi removida.
            logger.exception("audio_file_delete_failed", key=key)


async def run_worker(
    session_factory: SessionFactory,
    llm: LLMProvider,
    tts: TTSProvider,
    storage: AudioStorage,
    clock: Clock,
    processing_config: ProcessingConfig,
    audio_config: AudioConfig,
    *,
    stop: asyncio.Event,
    poll_seconds: float,
    heartbeat_path: Path,
    heartbeat_seconds: float = HEARTBEAT_SECONDS,
    exercise_config: ExerciseConfig | None = None,
    monotonic: Callable[[], float] = time.monotonic,
) -> None:
    """Roda até `stop` ser ligado; o item em curso termina antes de sair."""
    exercise_config = exercise_config or ExerciseConfig()
    async with session_factory() as db:
        reset_terms = await reset_interrupted(db)
        reset_clips = await reset_interrupted_audio(db)
        reset_material = await reset_interrupted_material(db)
        reset_translations = await reset_interrupted_translations(db)
    logger.info(
        "worker_started",
        reset_terms=reset_terms,
        reset_material=reset_material,
        reset_clips=reset_clips,
        reset_translations=reset_translations,
        model=llm.model,
        voices={language.value: voice for language, voice in audio_config.voices.items()},
    )

    heartbeat = asyncio.create_task(_heartbeat(heartbeat_path, heartbeat_seconds))
    last_reconcile: float | None = None
    audio_paused_until: datetime | None = None
    translations_paused_until: datetime | None = None
    try:
        while not stop.is_set():
            busy = False
            try:
                if await process_next(session_factory, llm, clock, processing_config):
                    continue
                if last_reconcile is None or monotonic() - last_reconcile >= poll_seconds:
                    await _reconcile(
                        session_factory, storage, audio_config, exercise_config, clock.now()
                    )
                    last_reconcile = monotonic()
                if translations_paused_until is None or clock.now() >= translations_paused_until:
                    translations_paused_until = None
                    translated = await process_next_translation(
                        session_factory, llm, clock, processing_config
                    )
                    if translated is TranslationOutcome.CONFIG_ERROR:
                        translations_paused_until = clock.now() + timedelta(
                            seconds=TRANSLATION_CONFIG_PAUSE_SECONDS
                        )
                        logger.warning(
                            "translation_queue_paused",
                            until=translations_paused_until.isoformat(),
                        )
                    elif translated is not None:
                        continue
                if await process_next_material(session_factory, llm, clock, processing_config):
                    continue
                if audio_paused_until is None or clock.now() >= audio_paused_until:
                    audio_paused_until = None
                    outcome = await process_next_audio(
                        session_factory, tts, storage, clock, audio_config
                    )
                    if outcome in PAUSING_OUTCOMES:
                        audio_paused_until = clock.now() + timedelta(
                            seconds=audio_config.config_error_pause_seconds
                        )
                        logger.warning("audio_queue_paused", until=audio_paused_until.isoformat())
                    else:
                        busy = outcome is not None
            except Exception:
                # Ex.: banco indisponível. Tenta de novo na próxima volta.
                logger.exception("worker_iteration_failed")
            if not busy:
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(stop.wait(), timeout=poll_seconds)
    finally:
        heartbeat.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await heartbeat
        logger.info("worker_stopped")
