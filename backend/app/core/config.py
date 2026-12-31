"""Configuração da aplicação a partir de variáveis de ambiente e de /run/secrets."""

import re
import tempfile
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

_SECRETS_DIR = Path("/run/secrets")
_RATE_LIMIT_PATTERN = re.compile(r"^\s*(\d+)\s*/\s*(second|minute|hour)\s*$")
_RATE_LIMIT_WINDOWS = {"second": 1, "minute": 60, "hour": 3600}


def _parse_rate_limit(name: str, value: str) -> tuple[int, int]:
    """`"5/minute"` → `(5, 60)`: (limite, janela em segundos)."""
    match = _RATE_LIMIT_PATTERN.match(value)
    if match is None:
        raise ValueError(f"{name} inválido: {value!r} (esperado '<n>/second|minute|hour')")
    return int(match.group(1)), _RATE_LIMIT_WINDOWS[match.group(2)]


class Settings(BaseSettings):
    """Precedência: variáveis de ambiente > arquivos em /run/secrets > defaults.

    Não há `env_file`: o `justfile` carrega o `.env` em dev e o Compose injeta
    o `env_file` em produção. Os defaults servem para desenvolvimento.
    """

    model_config = SettingsConfigDict(
        secrets_dir=_SECRETS_DIR if _SECRETS_DIR.is_dir() else None,
        extra="ignore",
    )

    app_env: Literal["development", "test", "production"] = "development"
    app_domain: str = "localhost"
    api_port: int = 8000  # Porta da API em dev (uvicorn e origem permitida)
    log_level: str = "INFO"
    log_format: Literal["console", "json"] = "console"

    # Monitoramento (ADR 0025). Sem DSN, nada é enviado.
    sentry_dsn: str | None = None
    sentry_release: str | None = None

    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "vocab"
    postgres_user: str = "vocab"
    postgres_password: SecretStr = SecretStr("vocab")

    session_cookie_name: str = "vocab_session"
    session_ttl_days: int = 60
    session_cookie_secure: bool = False
    login_rate_limit: str = "5/minute"
    signup_rate_limit: str = "20/minute"

    # Login do Google. Sem as duas credenciais, fica desligado.
    google_client_id: str | None = None
    google_client_secret: SecretStr | None = None
    google_timeout_seconds: float = 10

    seed_user_email: str = "dev@example.com"
    seed_user_password: SecretStr = SecretStr("dev-password-123")

    # Enriquecimento por IA. Sem chave, as chamadas falham e os termos terminam `failed`.
    gemini_api_key: SecretStr | None = None
    llm_model: str = "gemini-3.5-flash-lite"
    llm_input_usd_per_mtok: Decimal = Decimal("0.30")
    llm_output_usd_per_mtok: Decimal = Decimal("2.50")
    llm_timeout_seconds: float = 60
    llm_temperature: float = 0.4
    llm_thinking_level: Literal["minimal", "low", "medium", "high"] | None = "minimal"
    worker_poll_seconds: float = 5
    enrichment_retry_base_seconds: float = 2
    worker_heartbeat_path: Path = Path(tempfile.gettempdir()) / "vocab-worker-heartbeat"

    # Áudio (TTS). Sem credencial, a fila de áudio fica pausada e o enriquecimento segue.
    tts_voice_en: str | None = "en-US-Chirp3-HD-Achird"
    tts_voice_ko: str | None = "ko-KR-Chirp3-HD-Achernar"
    tts_usd_per_mchar: Decimal = Decimal("30")
    tts_free_chars_per_month: int = 900_000
    tts_stop_at_free_tier: bool = True
    tts_timeout_seconds: float = 30
    tts_retry_base_seconds: float = 2
    tts_config_error_pause_seconds: float = 600
    gcp_tts_credentials_file: Path | None = None
    audio_storage_dir: Path = Path(".data/audio")

    # Lembretes (Web Push). Sem as chaves, nada é enviado.
    vapid_private_key: SecretStr | None = None
    vapid_public_key: str | None = None
    push_timeout_seconds: float = 10

    # Prática de frases (E5): avaliação e áudio da versão sugerida na própria API.
    practice_llm_timeout_seconds: float = 15
    practice_llm_thinking_level: Literal["minimal", "low", "medium", "high"] | None = "minimal"
    practice_retry_delay_seconds: float = 1
    practice_tts_timeout_seconds: float = 8
    practice_recording_max_bytes: int = 2_000_000

    # Captura em português (F-24): busca na própria API.
    suggestion_llm_timeout_seconds: float = 12
    suggestion_llm_thinking_level: Literal["minimal", "low", "medium", "high"] | None = "minimal"
    suggestion_retry_delay_seconds: float = 1

    # Escada de exercícios (F-08): estabilidade (dias) que abre os degraus 2 e 3.
    exercise_tier2_days: int = 7
    exercise_tier3_days: int = 14

    @field_validator(
        "sentry_dsn",
        "sentry_release",
        "google_client_id",
        "google_client_secret",
        "gemini_api_key",
        "llm_thinking_level",
        "gcp_tts_credentials_file",
        "tts_voice_en",
        "tts_voice_ko",
        "practice_llm_thinking_level",
        "suggestion_llm_thinking_level",
        "vapid_private_key",
        "vapid_public_key",
        mode="before",
    )
    @classmethod
    def _empty_as_none(cls, value: object) -> object:
        # `.env` com `CHAVE=` vazio significa "não definido".
        return None if value == "" else value

    @model_validator(mode="after")
    def _validate(self) -> Self:
        # Valida o formato cedo para falhar no boot, não no primeiro login.
        _ = self.login_rate_limit_parsed, self.signup_rate_limit_parsed
        if not 0 < self.exercise_tier2_days < self.exercise_tier3_days:
            raise ValueError(
                "EXERCISE_TIER2_DAYS e EXERCISE_TIER3_DAYS devem satisfazer 0 < tier2 < tier3"
            )
        if self.app_env == "production":
            if not self.session_cookie_secure:
                raise ValueError("SESSION_COOKIE_SECURE deve ser true em produção")
            if self.log_format != "json":
                raise ValueError("LOG_FORMAT deve ser json em produção")
        return self

    @property
    def database_url(self) -> URL:
        return URL.create(
            "postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )

    @property
    def allowed_origins(self) -> list[str]:
        if self.app_env == "production":
            return [self.public_base_url]
        return [self.public_base_url, f"http://localhost:{self.api_port}"]

    @property
    def public_base_url(self) -> str:
        """Endereço do app para quem usa: links de convite e retorno do Google."""
        if self.app_env == "production":
            return f"https://{self.app_domain}"
        return "http://localhost:5173"

    @property
    def google_login_enabled(self) -> bool:
        return self.google_client_id is not None and self.google_client_secret is not None

    @property
    def login_rate_limit_parsed(self) -> tuple[int, int]:
        return _parse_rate_limit("LOGIN_RATE_LIMIT", self.login_rate_limit)

    @property
    def signup_rate_limit_parsed(self) -> tuple[int, int]:
        return _parse_rate_limit("SIGNUP_RATE_LIMIT", self.signup_rate_limit)


@lru_cache
def get_settings() -> Settings:
    return Settings()
