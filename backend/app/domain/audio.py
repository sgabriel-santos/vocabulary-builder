"""Regras puras do áudio dos termos e das frases: identidade, estados, mês de franquia e custo.

Sem I/O.
"""

import hashlib
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, time
from decimal import Decimal
from enum import StrEnum

from app.domain.enrichment import BUSINESS_TZ
from app.domain.languages import Language

MAX_AUDIO_ATTEMPTS = 3


class AudioStatus(StrEnum):
    PENDING = "pending"
    GENERATING = "generating"
    READY = "ready"
    FAILED = "failed"


class AudioUiStatus(StrEnum):
    READY = "ready"
    GENERATING = "generating"
    FAILED = "failed"


@dataclass(frozen=True)
class AudioConfig:
    voices: Mapping[Language, str | None]
    usd_per_mchar: Decimal
    free_chars_per_month: int
    stop_at_free_tier: bool
    retry_base_seconds: float
    config_error_pause_seconds: float


def voice_for(config: AudioConfig, language: Language) -> str | None:
    """`None`: voz do idioma não configurada, sem áudio para ele."""
    return config.voices.get(language)


# --- Identidade (RN-002) ---


def normalize_audio_text(text: str) -> str | None:
    """Só o espaço nas pontas é desconsiderado; texto vazio não tem áudio."""
    cleaned = text.strip()
    return cleaned or None


def text_hash(text: str) -> bytes:
    return hashlib.sha256(text.encode("utf-8")).digest()


def storage_key(user_id: uuid.UUID, clip_id: uuid.UUID) -> str:
    return f"{user_id}/{clip_id}.mp3"


# --- Estado exibido (RF-005) ---

_UI_STATUS = {
    AudioStatus.PENDING: AudioUiStatus.GENERATING,
    AudioStatus.GENERATING: AudioUiStatus.GENERATING,
    AudioStatus.READY: AudioUiStatus.READY,
    AudioStatus.FAILED: AudioUiStatus.FAILED,
}


def ui_status(status: AudioStatus | None) -> AudioUiStatus:
    """Texto ainda sem linha em `audio_clips` também aparece como "gerando"."""
    if status is None:
        return AudioUiStatus.GENERATING
    return _UI_STATUS[status]


# --- Franquia mensal e custo (RN-004, RN-007) ---

_COST_QUANTUM = Decimal("0.00000001")
_CHARS_PER_PRICE_UNIT = Decimal(1_000_000)


def month_start_utc(now: datetime) -> datetime:
    """Primeiro dia do mês de Brasília de `now`, à meia-noite, em UTC."""
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    local_month = now.astimezone(BUSINESS_TZ).date().replace(day=1)
    return datetime.combine(local_month, time.min, tzinfo=BUSINESS_TZ).astimezone(UTC)


def tts_cost(
    chars: int, month_chars_before: int, free_chars: int, usd_per_mchar: Decimal
) -> Decimal:
    """Custo real: só os caracteres que passam da franquia do mês são cobrados."""
    billable = max(0, month_chars_before + chars - max(free_chars, month_chars_before))
    return (Decimal(billable) * usd_per_mchar / _CHARS_PER_PRICE_UNIT).quantize(_COST_QUANTUM)
