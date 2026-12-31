"""Composition root: providers de dependências usados via `Depends`.

Os testes trocam providers com `app.dependency_overrides`.
"""

import random
from collections.abc import AsyncIterator
from functools import lru_cache
from pathlib import Path

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.clock import SystemClock
from app.adapters.identity.google import GoogleOpenIdProvider
from app.adapters.llm.gemini import GeminiProvider
from app.adapters.push.web_push import WebPushSender
from app.adapters.scheduling.fsrs_scheduler import FsrsScheduler
from app.adapters.security.argon2_hasher import Argon2PasswordHasher
from app.adapters.storage.filesystem import FilesystemAudioStorage
from app.adapters.tts.google_cloud import GoogleCloudTTS
from app.application.practice.config import PracticeConfig
from app.application.session import SessionFactory
from app.application.suggestions.config import SuggestionConfig
from app.core.config import Settings
from app.domain.audio import AudioConfig
from app.domain.exercises import ExerciseConfig
from app.domain.languages import Language
from app.ports.audio_storage import AudioStorage
from app.ports.clock import Clock
from app.ports.identity import GoogleIdentityProvider
from app.ports.llm import LLMProvider
from app.ports.password_hasher import PasswordHasher
from app.ports.push import PushSender
from app.ports.scheduler import Scheduler
from app.ports.tts import TTSProvider


def get_settings_dep(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


async def get_db_session(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.sessionmaker() as session:
        yield session


def get_session_factory(request: Request) -> SessionFactory:
    """Sessões próprias, fora da sessão da requisição (avaliação protegida da prática)."""
    factory: SessionFactory = request.app.state.sessionmaker
    return factory


def get_clock() -> Clock:
    return SystemClock()


def get_random() -> random.Random:
    return random.Random()  # noqa: S311 - sorteio de termos, sem uso criptográfico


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


def get_practice_llm_provider(settings: Settings) -> LLMProvider:
    api_key = settings.gemini_api_key.get_secret_value() if settings.gemini_api_key else None
    return _api_gemini(
        api_key,
        settings.llm_model,
        settings.practice_llm_timeout_seconds,
        settings.llm_temperature,
        settings.practice_llm_thinking_level,
    )


@lru_cache
def _api_gemini(
    api_key: str | None,
    model: str,
    timeout_seconds: float,
    temperature: float,
    thinking_level: str | None,
) -> GeminiProvider:
    # Um cliente por processo na API (o `Settings` não é hashable, por isso os argumentos soltos).
    return GeminiProvider(
        api_key=api_key,
        model=model,
        timeout_seconds=timeout_seconds,
        temperature=temperature,
        thinking_level=thinking_level,
    )


def get_practice_config(settings: Settings) -> PracticeConfig:
    return PracticeConfig(
        input_usd_per_mtok=settings.llm_input_usd_per_mtok,
        output_usd_per_mtok=settings.llm_output_usd_per_mtok,
        retry_delay_seconds=settings.practice_retry_delay_seconds,
        recording_max_bytes=settings.practice_recording_max_bytes,
    )


def get_suggestion_llm_provider(settings: Settings) -> LLMProvider:
    api_key = settings.gemini_api_key.get_secret_value() if settings.gemini_api_key else None
    return _api_gemini(
        api_key,
        settings.llm_model,
        settings.suggestion_llm_timeout_seconds,
        settings.llm_temperature,
        settings.suggestion_llm_thinking_level,
    )


def get_suggestion_config(settings: Settings) -> SuggestionConfig:
    return SuggestionConfig(
        input_usd_per_mtok=settings.llm_input_usd_per_mtok,
        output_usd_per_mtok=settings.llm_output_usd_per_mtok,
        retry_delay_seconds=settings.suggestion_retry_delay_seconds,
    )


def get_exercise_config(settings: Settings) -> ExerciseConfig:
    return ExerciseConfig(
        tier2_days=settings.exercise_tier2_days, tier3_days=settings.exercise_tier3_days
    )


def get_audio_config(settings: Settings) -> AudioConfig:
    return AudioConfig(
        voices={Language.EN: settings.tts_voice_en, Language.KO: settings.tts_voice_ko},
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
        timeout_seconds=settings.tts_timeout_seconds,
    )


def get_practice_tts_provider(settings: Settings) -> TTSProvider:
    return _practice_tts(
        settings.gcp_tts_credentials_file,
        settings.practice_tts_timeout_seconds,
    )


@lru_cache
def _practice_tts(credentials_file: Path | None, timeout_seconds: float) -> GoogleCloudTTS:
    # Um cliente por processo na API, com o tempo limite curto da síntese na requisição.
    return GoogleCloudTTS(
        credentials_file=credentials_file,
        timeout_seconds=timeout_seconds,
    )


def get_google_identity(settings: Settings) -> GoogleIdentityProvider | None:
    """None sem as duas credenciais: o login do Google fica desligado."""
    if settings.google_client_id is None or settings.google_client_secret is None:
        return None
    return _google_identity(
        settings.google_client_id,
        settings.google_client_secret.get_secret_value(),
        f"{settings.public_base_url}/api/v1/auth/google/callback",
        settings.google_timeout_seconds,
    )


@lru_cache
def _google_identity(
    client_id: str, client_secret: str, redirect_uri: str, timeout_seconds: float
) -> GoogleOpenIdProvider:
    # Um cliente HTTP por processo na API.
    return GoogleOpenIdProvider(
        client_id=client_id,
        client_secret=client_secret,
        redirect_uri=redirect_uri,
        clock=get_clock(),
        timeout_seconds=timeout_seconds,
    )


def get_push_sender(settings: Settings) -> PushSender | None:
    """None sem o par de chaves; quem envia confere se as duas combinam."""
    if settings.vapid_private_key is None or settings.vapid_public_key is None:
        return None
    return WebPushSender(
        private_key=settings.vapid_private_key.get_secret_value(),
        subject=f"https://{settings.app_domain}",
        clock=get_clock(),
        timeout_seconds=settings.push_timeout_seconds,
    )
