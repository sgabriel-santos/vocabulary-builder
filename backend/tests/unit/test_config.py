from decimal import Decimal
from pathlib import Path

import pytest

from app.adapters.llm.gemini import GeminiProvider
from app.adapters.storage.filesystem import FilesystemAudioStorage
from app.adapters.tts.google_cloud import GoogleCloudTTS
from app.application.practice.config import PracticeConfig
from app.core.config import Settings
from app.core.container import (
    get_audio_config,
    get_audio_storage,
    get_exercise_config,
    get_llm_provider,
    get_practice_config,
    get_practice_llm_provider,
    get_practice_tts_provider,
    get_tts_provider,
)
from app.domain.audio import AudioConfig
from app.domain.languages import Language

_PROVIDER_ENV = (
    "GEMINI_API_KEY",
    "LLM_MODEL",
    "LLM_INPUT_USD_PER_MTOK",
    "LLM_OUTPUT_USD_PER_MTOK",
    "LLM_THINKING_LEVEL",
    "TTS_VOICE_EN",
    "TTS_VOICE_KO",
    "TTS_USD_PER_MCHAR",
    "TTS_FREE_CHARS_PER_MONTH",
    "TTS_STOP_AT_FREE_TIER",
    "TTS_TIMEOUT_SECONDS",
    "TTS_RETRY_BASE_SECONDS",
    "TTS_CONFIG_ERROR_PAUSE_SECONDS",
    "GCP_TTS_CREDENTIALS_FILE",
    "AUDIO_STORAGE_DIR",
    "PRACTICE_LLM_TIMEOUT_SECONDS",
    "PRACTICE_LLM_THINKING_LEVEL",
    "PRACTICE_RETRY_DELAY_SECONDS",
    "PRACTICE_TTS_TIMEOUT_SECONDS",
    "PRACTICE_RECORDING_MAX_BYTES",
)


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    # O `just` carrega o .env local no ambiente.
    for name in _PROVIDER_ENV:
        monkeypatch.delenv(name, raising=False)


def test_llm_prices_are_decimal(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_INPUT_USD_PER_MTOK", "0.25")

    settings = Settings(_secrets_dir=None)

    assert settings.llm_input_usd_per_mtok == Decimal("0.25")
    assert settings.llm_output_usd_per_mtok == Decimal("2.50")


def test_gemini_key_is_read_from_secrets_dir(tmp_path: Path) -> None:
    (tmp_path / "gemini_api_key").write_text("secret-key")

    settings = Settings(_secrets_dir=tmp_path)

    assert settings.gemini_api_key is not None
    assert settings.gemini_api_key.get_secret_value() == "secret-key"


@pytest.mark.parametrize(
    "name",
    [
        "GEMINI_API_KEY",
        "LLM_THINKING_LEVEL",
        "GCP_TTS_CREDENTIALS_FILE",
        "PRACTICE_LLM_THINKING_LEVEL",
    ],
)
def test_empty_values_mean_unset(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    monkeypatch.setenv(name, "")

    settings = Settings(_secrets_dir=None)

    assert getattr(settings, name.lower()) is None


def test_invalid_thinking_level_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_THINKING_LEVEL", "extreme")

    with pytest.raises(ValueError, match="llm_thinking_level"):
        Settings(_secrets_dir=None)


def test_llm_provider_is_built_from_settings() -> None:
    provider = get_llm_provider(Settings(_secrets_dir=None, llm_model="gemini-3.1-flash-lite"))

    assert (provider.provider, provider.model) == ("gemini", "gemini-3.1-flash-lite")


def test_tts_defaults() -> None:
    settings = Settings(_secrets_dir=None)

    assert settings.tts_voice_en == "en-US-Chirp3-HD-Achird"
    assert settings.tts_voice_ko == "ko-KR-Chirp3-HD-Achernar"
    assert settings.tts_usd_per_mchar == Decimal("30")
    assert settings.tts_free_chars_per_month == 900_000
    assert settings.tts_stop_at_free_tier is True
    assert settings.gcp_tts_credentials_file is None
    assert settings.audio_storage_dir == Path(".data/audio")


def test_tts_credentials_file_is_a_path(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GCP_TTS_CREDENTIALS_FILE", "/run/secrets/gcp_tts_credentials")

    settings = Settings(_secrets_dir=None)

    assert settings.gcp_tts_credentials_file == Path("/run/secrets/gcp_tts_credentials")


def test_audio_dependencies_are_built_from_settings(tmp_path: Path) -> None:
    settings = Settings(
        _secrets_dir=None,
        tts_voice_en="en-US-Chirp3-HD-Charon",
        tts_free_chars_per_month=0,
        tts_stop_at_free_tier=False,
        tts_config_error_pause_seconds=60,
        audio_storage_dir=tmp_path,
    )

    assert get_audio_config(settings) == AudioConfig(
        voices={
            Language.EN: "en-US-Chirp3-HD-Charon",
            Language.KO: "ko-KR-Chirp3-HD-Achernar",
        },
        usd_per_mchar=Decimal("30"),
        free_chars_per_month=0,
        stop_at_free_tier=False,
        retry_base_seconds=2,
        config_error_pause_seconds=60,
    )
    assert isinstance(get_audio_storage(settings), FilesystemAudioStorage)
    provider = get_tts_provider(settings)
    assert provider.provider == "google_cloud_tts"


def test_practice_defaults() -> None:
    settings = Settings(_secrets_dir=None)

    assert settings.practice_llm_timeout_seconds == 15
    assert settings.practice_llm_thinking_level == "minimal"
    assert settings.practice_retry_delay_seconds == 1
    assert settings.practice_tts_timeout_seconds == 8
    assert settings.practice_recording_max_bytes == 2_000_000


def test_practice_dependencies_are_built_from_settings() -> None:
    settings = Settings(
        _secrets_dir=None,
        llm_model="gemini-3.1-flash-lite",
        llm_input_usd_per_mtok=Decimal("0.10"),
        practice_retry_delay_seconds=0.5,
        practice_llm_thinking_level="low",
    )

    assert get_practice_config(settings) == PracticeConfig(
        input_usd_per_mtok=Decimal("0.10"),
        output_usd_per_mtok=Decimal("2.50"),
        retry_delay_seconds=0.5,
        recording_max_bytes=2_000_000,
    )
    provider = get_practice_llm_provider(settings)
    assert isinstance(provider, GeminiProvider)
    assert (provider.provider, provider.model) == ("gemini", "gemini-3.1-flash-lite")
    assert provider._thinking_level == "low"
    # Um provedor por processo: o cliente HTTP é reaproveitado entre as requisições.
    assert get_practice_llm_provider(settings) is provider


def test_practice_tts_provider_uses_the_short_timeout_and_is_cached() -> None:
    settings = Settings(
        _secrets_dir=None,
        practice_tts_timeout_seconds=8,
    )

    provider = get_practice_tts_provider(settings)

    assert isinstance(provider, GoogleCloudTTS)
    assert provider._http.timeout.read == 8
    assert get_practice_tts_provider(settings) is provider


def test_empty_ko_voice_means_not_configured() -> None:
    settings = Settings(_secrets_dir=None, tts_voice_ko="")

    assert settings.tts_voice_ko is None
    assert get_audio_config(settings).voices[Language.KO] is None


def test_exercise_tiers_default_and_accept_valid_values(monkeypatch: pytest.MonkeyPatch) -> None:
    assert Settings(_secrets_dir=None).exercise_tier2_days == 7
    monkeypatch.setenv("EXERCISE_TIER2_DAYS", "3")
    monkeypatch.setenv("EXERCISE_TIER3_DAYS", "10")

    config = get_exercise_config(Settings(_secrets_dir=None))

    assert (config.tier2_days, config.tier3_days) == (3, 10)


@pytest.mark.parametrize(("tier2", "tier3"), [("21", "7"), ("0", "21"), ("7", "7")])
def test_invalid_exercise_tiers_fail_at_boot(
    monkeypatch: pytest.MonkeyPatch, tier2: str, tier3: str
) -> None:
    monkeypatch.setenv("EXERCISE_TIER2_DAYS", tier2)
    monkeypatch.setenv("EXERCISE_TIER3_DAYS", tier3)

    with pytest.raises(ValueError, match="EXERCISE_TIER"):
        Settings(_secrets_dir=None)
