from decimal import Decimal
from pathlib import Path

import pytest

from app.core.config import Settings
from app.core.container import get_llm_provider

_LLM_ENV = (
    "GEMINI_API_KEY",
    "LLM_MODEL",
    "LLM_INPUT_USD_PER_MTOK",
    "LLM_OUTPUT_USD_PER_MTOK",
    "LLM_THINKING_LEVEL",
)


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    # O `just` carrega o .env local no ambiente.
    for name in _LLM_ENV:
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


@pytest.mark.parametrize("name", ["GEMINI_API_KEY", "LLM_THINKING_LEVEL"])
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
