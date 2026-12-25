"""Regras puras do enriquecimento por IA: schema da resposta, validação, texto, gatilhos e custo.

Sem I/O.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, time
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from typing import Annotated
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field

from app.domain.terms import TERM_MAX, TermStatus, display_text, nfc, normalize_term

PART_OF_SPEECH_MAX = 30
DEFINITION_MAX = 300
TRANSLATION_MAX = 200
IPA_MAX = 200
SENTENCE_MAX = 300
SENTENCE_TRANSLATION_MAX = 300
CONFUSION_EXPLANATION_MAX = 300
COMMON_SENSES_MIN = 1
COMMON_SENSES_MAX = 5
INFLECTIONS_MAX = 10
COLLOCATIONS_MAX = 8
SYNONYMS_MAX = 6
ANTONYMS_MAX = 6
CONFUSIONS_MAX = 3
EXAMPLE_SENTENCES_MIN = 3
EXAMPLE_SENTENCES_MAX = 5

INTERESTS_MAX = 500
DAILY_COST_LIMIT_MAX = Decimal("10.00")
DEFAULT_DAILY_COST_LIMIT = Decimal("0.50")

BUSINESS_TZ = ZoneInfo("America/Sao_Paulo")


class Register(StrEnum):
    FORMAL = "formal"
    NEUTRAL = "neutral"
    INFORMAL = "informal"
    SLANG = "slang"
    OFFENSIVE = "offensive"
    TECHNICAL = "technical"


class CefrLevel(StrEnum):
    A1 = "A1"
    A2 = "A2"
    B1 = "B1"
    B2 = "B2"
    C1 = "C1"
    C2 = "C2"


DEFAULT_CEFR_LEVEL = CefrLevel.B1


class Frequency(StrEnum):
    VERY_COMMON = "very_common"
    COMMON = "common"
    UNCOMMON = "uncommon"
    RARE = "rare"


class SentenceOrigin(StrEnum):
    AI_GENERATED = "ai_generated"
    USER_WRITTEN = "user_written"


class ProviderOperation(StrEnum):
    ENRICH_TERM = "enrich_term"
    ENRICH_TERM_REPAIR = "enrich_term_repair"
    SYNTHESIZE_SPEECH = "synthesize_speech"
    EVALUATE_SENTENCE = "evaluate_sentence"
    EVALUATE_SENTENCE_REPAIR = "evaluate_sentence_repair"
    DISTRACTORS = "distractors"
    DISTRACTORS_REPAIR = "distractors_repair"
    GAP_SENTENCE = "gap_sentence"
    GAP_SENTENCE_REPAIR = "gap_sentence_repair"
    TRANSLATE_CONTEXT = "translate_context"
    TRANSLATE_CONTEXT_REPAIR = "translate_context_repair"


class ProcessingOutcome(StrEnum):
    READY = "ready"
    UNRECOGNIZED = "unrecognized"
    FAILED = "failed"


# --- Erros de entrada do usuário (códigos traduzidos pelo frontend) ---


class EnrichmentErrorCode(StrEnum):
    INVALID_CEFR = "invalid_cefr"
    TOO_LONG = "too_long"
    INVALID_COST_LIMIT = "invalid_cost_limit"
    FIELD_REQUIRED = "field_required"
    INVALID_SENSE = "invalid_sense"
    SENTENCE_REQUIRED = "sentence_required"
    INVALID_TERM_TYPE = "invalid_term_type"


# Não pode ser frozen: o Python atribui __traceback__ à exceção.
@dataclass(eq=False)
class EnrichmentInputError(Exception):
    code: EnrichmentErrorCode
    field: str | None = None
    max: int | None = None

    def __post_init__(self) -> None:
        super().__init__(self.code, self.field, self.max)


# --- Configurações do usuário (RF-017, RF-019) ---

_CENTS = Decimal("0.01")


@dataclass(frozen=True)
class ValidatedSettings:
    interests: str | None
    daily_cost_limit_usd: Decimal


def validate_settings(*, interests: str | None, daily_cost_limit_usd: Decimal) -> ValidatedSettings:
    cleaned = (interests or "").strip() or None
    if cleaned is not None and len(cleaned) > INTERESTS_MAX:
        raise EnrichmentInputError(EnrichmentErrorCode.TOO_LONG, "interests", INTERESTS_MAX)

    try:
        in_range = 0 <= daily_cost_limit_usd <= DAILY_COST_LIMIT_MAX
        whole_cents = daily_cost_limit_usd == daily_cost_limit_usd.quantize(_CENTS)
    except InvalidOperation:  # NaN, infinito
        in_range = whole_cents = False
    if not (in_range and whole_cents):
        raise EnrichmentInputError(EnrichmentErrorCode.INVALID_COST_LIMIT, "daily_cost_limit_usd")

    return ValidatedSettings(cleaned, daily_cost_limit_usd.quantize(_CENTS))


# --- Frases próprias (RF-008) ---


def _required_text(value: str, field: str, max_length: int) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise EnrichmentInputError(EnrichmentErrorCode.FIELD_REQUIRED, field, max_length)
    if len(cleaned) > max_length:
        raise EnrichmentInputError(EnrichmentErrorCode.TOO_LONG, field, max_length)
    return cleaned


@dataclass(frozen=True)
class ValidatedSentence:
    text: str
    translation_pt: str | None


def validate_user_sentence(text: str, translation_pt: str | None) -> ValidatedSentence:
    cleaned = nfc(text).strip()
    if not cleaned:
        raise EnrichmentInputError(EnrichmentErrorCode.SENTENCE_REQUIRED, "text", SENTENCE_MAX)
    if len(cleaned) > SENTENCE_MAX:
        raise EnrichmentInputError(EnrichmentErrorCode.TOO_LONG, "text", SENTENCE_MAX)
    translation = (translation_pt or "").strip() or None
    if translation is not None and len(translation) > SENTENCE_TRANSLATION_MAX:
        raise EnrichmentInputError(
            EnrichmentErrorCode.TOO_LONG, "translation_pt", SENTENCE_TRANSLATION_MAX
        )
    return ValidatedSentence(cleaned, translation)


# --- Tipos comuns da resposta da IA (RF-002, RN-001 a RN-004) ---


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


ShortText = Annotated[str, Field(min_length=1, max_length=TERM_MAX)]


class OccurrenceSense(_Strict):
    occurrence: int = Field(ge=1, description="1-based number of the occurrence in the request")
    sense: int = Field(ge=1, description="1-based index in senses")


class Confusion(_Strict):
    term: ShortText
    explanation_pt: str = Field(min_length=1, max_length=CONFUSION_EXPLANATION_MAX)


@dataclass(frozen=True)
class EnrichmentRequest:
    term_text: str
    occurrence_numbers: tuple[int, ...]


class EnrichmentValidationError(Exception):
    """Mensagem em inglês: volta para a IA na chamada de correção (RN-008)."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def _check_senses(common_flags: list[bool]) -> list[str]:
    problems = []
    common = sum(common_flags)
    if not COMMON_SENSES_MIN <= common <= COMMON_SENSES_MAX:
        problems.append(
            f"senses must have {COMMON_SENSES_MIN} to {COMMON_SENSES_MAX} senses with "
            f"is_common=true (got {common})"
        )
    first_uncommon = next((i for i, c in enumerate(common_flags) if not c), len(common_flags))
    if any(common_flags[first_uncommon:]):
        problems.append("senses with is_common=true must come before the other senses")
    return problems


def _check_occurrence_senses(
    entries: list[OccurrenceSense], senses_count: int, request: EnrichmentRequest
) -> tuple[list[str], set[int]]:
    """RN-003: cada ocorrência com frase aparece uma vez e aponta para um sentido existente."""
    problems = []
    expected = set(request.occurrence_numbers)
    seen: set[int] = set()
    used_senses: set[int] = set()
    for entry in entries:
        if entry.occurrence not in expected:
            problems.append(
                f"occurrence_senses references occurrence {entry.occurrence}, which does not exist"
            )
        elif entry.occurrence in seen:
            problems.append(f"occurrence {entry.occurrence} appears more than once")
        seen.add(entry.occurrence)
        if entry.sense > senses_count:
            problems.append(
                f"occurrence {entry.occurrence} references sense {entry.sense}, "
                "which does not exist"
            )
        used_senses.add(entry.sense)
    problems += [
        f"occurrence {n} is missing from occurrence_senses" for n in sorted(expected - seen)
    ]
    return problems, used_senses


# --- Texto do termo: lema, correção e colisão (RN-005 a RN-007) ---


@dataclass(frozen=True)
class KeepText:
    pass


@dataclass(frozen=True)
class ApplyText:
    display: str
    normalized: str
    corrected_from: str | None


@dataclass(frozen=True)
class ProposeMerge:
    target_id: uuid.UUID


type TextDecision = KeepText | ApplyText | ProposeMerge


def decide_text(
    *,
    current_text: str,
    current_normalized: str,
    text_confirmed: bool,
    canonical_form: str,
    is_spelling_correction: bool,
    colliding_term_id: uuid.UUID | None,
) -> TextDecision:
    """`colliding_term_id`: outro termo do usuário com o texto normalizado da forma canônica."""
    canonical_normalized = normalize_term(canonical_form)
    if canonical_normalized == current_normalized or text_confirmed:
        return KeepText()
    if colliding_term_id is not None:
        return ProposeMerge(colliding_term_id)
    return ApplyText(
        display=display_text(canonical_form),
        normalized=canonical_normalized,
        corrected_from=current_text if is_spelling_correction else None,
    )


# --- Gatilhos de reprocessamento (RN-010, RN-011, RN-013) ---


class TriggerReason(StrEnum):
    NEW_OCCURRENCE = "new_occurrence"
    TEXT_EDITED = "text_edited"
    MERGE = "merge"
    MANUAL = "manual"
    REPROCESS_FAILED = "reprocess_failed"
    PROMPT_UPGRADE = "prompt_upgrade"


class TriggerEffect(StrEnum):
    NONE = "none"
    FLAG_REPROCESS_REQUESTED = "flag_reprocess_requested"
    FLAG_NEW_CONTEXT = "flag_new_context"
    ENQUEUE = "enqueue"


_AUTOMATIC_REASONS = {TriggerReason.NEW_OCCURRENCE, TriggerReason.TEXT_EDITED}


def trigger_effect(
    status: TermStatus, has_manual_edits: bool, reason: TriggerReason
) -> TriggerEffect:
    if status == TermStatus.PENDING:
        return TriggerEffect.NONE
    if status == TermStatus.ENRICHING:
        return TriggerEffect.FLAG_REPROCESS_REQUESTED
    if status == TermStatus.READY and has_manual_edits and reason in _AUTOMATIC_REASONS:
        return TriggerEffect.FLAG_NEW_CONTEXT
    return TriggerEffect.ENQUEUE


# --- Custo e dia (RN-014, RN-016) ---

_COST_QUANTUM = Decimal("0.00000001")
_TOKENS_PER_PRICE_UNIT = Decimal(1_000_000)


def estimate_cost(
    input_tokens: int | None,
    output_tokens: int | None,
    input_usd_per_mtok: Decimal,
    output_usd_per_mtok: Decimal,
) -> Decimal:
    cost = (
        Decimal(input_tokens or 0) * input_usd_per_mtok
        + Decimal(output_tokens or 0) * output_usd_per_mtok
    ) / _TOKENS_PER_PRICE_UNIT
    return cost.quantize(_COST_QUANTUM)


def day_start_utc(now: datetime) -> datetime:
    """Meia-noite de Brasília do dia de `now`, em UTC."""
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    local_date = now.astimezone(BUSINESS_TZ).date()
    return datetime.combine(local_date, time.min, tzinfo=BUSINESS_TZ).astimezone(UTC)
