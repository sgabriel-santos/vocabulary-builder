"""Worker de enriquecimento e áudio: `python -m app.workers`. Encerra no SIGTERM/SIGINT."""

import asyncio
import signal

import structlog

from app.adapters.clock import SystemClock
from app.adapters.db.engine import build_engine, build_sessionmaker
from app.application.enrichment.process import ProcessingConfig
from app.core.config import Settings, get_settings
from app.core.container import (
    get_audio_config,
    get_audio_storage,
    get_exercise_config,
    get_llm_provider,
    get_tts_provider,
)
from app.core.logging import configure_logging
from app.core.monitoring import configure_monitoring
from app.workers.loop import run_worker
from app.workers.reminders import start_reminders


async def _main(settings: Settings) -> None:
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop.set)

    if settings.gemini_api_key is None:
        structlog.get_logger(__name__).warning(
            "gemini_api_key_missing", detail="enrichment calls will fail"
        )
    if settings.gcp_tts_credentials_file is None:
        structlog.get_logger(__name__).warning(
            "gcp_tts_credentials_missing", detail="audio queue will pause"
        )

    engine = build_engine(settings)
    session_factory = build_sessionmaker(engine)
    reminders: asyncio.Task[None] | None = None
    try:
        reminders = start_reminders(settings, session_factory, stop=stop)
        await run_worker(
            session_factory,
            get_llm_provider(settings),
            get_tts_provider(settings),
            get_audio_storage(settings),
            SystemClock(),
            ProcessingConfig(
                input_usd_per_mtok=settings.llm_input_usd_per_mtok,
                output_usd_per_mtok=settings.llm_output_usd_per_mtok,
                retry_base_seconds=settings.enrichment_retry_base_seconds,
            ),
            get_audio_config(settings),
            stop=stop,
            poll_seconds=settings.worker_poll_seconds,
            heartbeat_path=settings.worker_heartbeat_path,
            exercise_config=get_exercise_config(settings),
        )
    finally:
        stop.set()
        if reminders is not None:
            await reminders  # o envio em curso termina antes de fechar o banco
        await engine.dispose()


def main() -> None:
    settings = get_settings()
    configure_logging(settings)
    configure_monitoring(settings, service="worker")
    asyncio.run(_main(settings))


if __name__ == "__main__":
    main()
