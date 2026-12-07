"""Composition root: providers de dependências usados via `Depends`.

Os testes trocam providers com `app.dependency_overrides`.
"""

from collections.abc import AsyncIterator
from functools import lru_cache

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.clock import SystemClock
from app.adapters.llm.gemini import GeminiProvider
from app.adapters.scheduling.fsrs_scheduler import FsrsScheduler
from app.adapters.security.argon2_hasher import Argon2PasswordHasher
from app.adapters.storage.filesystem import FilesystemAudioStorage
from app.adapters.tts.google_cloud import GoogleCloudTTS
from app.core.config import Settings
from app.domain.audio import AudioConfig
from app.ports.audio_storage import AudioStorage
from app.ports.clock import Clock
from app.ports.llm import LLMProvider
from app.ports.password_hasher import PasswordHasher
from app.ports.scheduler import Scheduler
from app.ports.tts import TTSProvider


def get_settings_dep(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


async def get_db_session(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.sessionmaker() as session:
        yield session


def get_clock() -> Clock:
    return SystemClock()


@lru_cache
def get_password_hasher() -> PasswordHasher:
    # Instância única por processo.
    return Argon2PasswordHasher()


@lru_cache
def get_scheduler() -> Scheduler:
    return FsrsScheduler()


def get_llm_provider(settings: Settings) -> LLMProvider:
    api_key = settings.gemini_api_key.get_secret_value() if settings.gemini_api_key else None
    return GeminiProvider(
        api_key=api_key,
        model=settings.llm_model,
        timeout_seconds=settings.llm_timeout_seconds,
        temperature=settings.llm_temperature,
        thinking_level=settings.llm_thinking_level,
    )


def get_audio_config(settings: Settings) -> AudioConfig:
    return AudioConfig(
        voice=settings.tts_voice,
        usd_per_mchar=settings.tts_usd_per_mchar,
        free_chars_per_month=settings.tts_free_chars_per_month,
        stop_at_free_tier=settings.tts_stop_at_free_tier,
        retry_base_seconds=settings.tts_retry_base_seconds,
        config_error_pause_seconds=settings.tts_config_error_pause_seconds,
    )


def get_audio_storage(settings: Settings) -> AudioStorage:
    return FilesystemAudioStorage(settings.audio_storage_dir)


def get_tts_provider(settings: Settings) -> TTSProvider:
    return GoogleCloudTTS(
        credentials_file=settings.gcp_tts_credentials_file,
        voice=settings.tts_voice,
        language_code=settings.tts_language_code,
        timeout_seconds=settings.tts_timeout_seconds,
    )
