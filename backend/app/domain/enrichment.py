"""Regras puras do enriquecimento por IA: schema da resposta, validação, texto, gatilhos e custo.

Sem I/O.
"""

import copy
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, time
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from typing import Annotated, Any
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from app.domain.terms import TERM_MAX, TermStatus, TermType, display_text, normalize_term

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
    cefr_level: CefrLevel
    interests: str | None
    daily_cost_limit_usd: Decimal


def validate_settings(
    *, cefr_level: str, interests: str | None, daily_cost_limit_usd: Decimal
) -> ValidatedSettings:
    try:
        level = CefrLevel(cefr_level)
    except ValueError:
        raise EnrichmentInputError(EnrichmentErrorCode.INVALID_CEFR, "cefr_level") from None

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

    return ValidatedSettings(level, cleaned, daily_cost_limit_usd.quantize(_CENTS))


# --- Edição do enriquecimento e frases próprias (RF-007, RF-008) ---


@dataclass(frozen=True)
class SensePatch:
    """`index` começa em 0, como em `payload["senses"]`; `None` mantém o valor atual."""

    index: int
    definition_en: str | None = None
    translation_pt: str | None = None


@dataclass(frozen=True)
class EnrichmentPatch:
    senses: tuple[SensePatch, ...] = ()
    ipa: str | None = None
    term_type: TermType | None = None
    register: Register | None = None


def _required_text(value: str, field: str, max_length: int) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise EnrichmentInputError(EnrichmentErrorCode.FIELD_REQUIRED, field, max_length)
    if len(cleaned) > max_length:
        raise EnrichmentInputError(EnrichmentErrorCode.TOO_LONG, field, max_length)
    return cleaned


def apply_enrichment_patch(payload: dict[str, Any], patch: EnrichmentPatch) -> dict[str, Any]:
    """Devolve um novo payload; não é possível adicionar, remover ou reordenar sentidos."""
    updated = copy.deepcopy(payload)
    senses: list[dict[str, Any]] = updated.get("senses") or []
    for sense_patch in patch.senses:
        if not 0 <= sense_patch.index < len(senses):
            raise EnrichmentInputError(EnrichmentErrorCode.INVALID_SENSE, "senses")
        sense = senses[sense_patch.index]
        if sense_patch.definition_en is not None:
            sense["definition_en"] = _required_text(
                sense_patch.definition_en, "definition_en", DEFINITION_MAX
            )
        if sense_patch.translation_pt is not None:
            sense["translation_pt"] = _required_text(
                sense_patch.translation_pt, "translation_pt", TRANSLATION_MAX
            )
    if patch.ipa is not None:
        ipa = patch.ipa.strip()
        if len(ipa) > IPA_MAX:
            raise EnrichmentInputError(EnrichmentErrorCode.TOO_LONG, "ipa", IPA_MAX)
        updated["ipa_us"] = ipa
    if patch.term_type is not None:
        updated["term_type"] = patch.term_type.value
    if patch.register is not None:
        updated["register"] = patch.register.value
    return updated


@dataclass(frozen=True)
class ValidatedSentence:
    text: str
    translation_pt: str | None


def validate_user_sentence(text: str, translation_pt: str | None) -> ValidatedSentence:
    cleaned = text.strip()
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


# --- Schema da resposta da IA (RF-002, RN-001 a RN-004) ---


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


ShortText = Annotated[str, Field(min_length=1, max_length=TERM_MAX)]


class Sense(_Strict):
    part_of_speech: str = Field(min_length=1, max_length=PART_OF_SPEECH_MAX)
    definition_en: str = Field(min_length=1, max_length=DEFINITION_MAX)
    translation_pt: str = Field(min_length=1, max_length=TRANSLATION_MAX)
    is_common: bool


class OccurrenceSense(_Strict):
    occurrence: int = Field(ge=1, description="1-based number of the occurrence in the request")
    sense: int = Field(ge=1, description="1-based index in senses")


class Confusion(_Strict):
    term: ShortText
    explanation_pt: str = Field(min_length=1, max_length=CONFUSION_EXPLANATION_MAX)


class GeneratedSentence(_Strict):
    text: str = Field(min_length=1, max_length=SENTENCE_MAX)
    translation_pt: str = Field(min_length=1, max_length=SENTENCE_TRANSLATION_MAX)
    sense: int = Field(ge=1, description="1-based index in senses")


class EnrichmentResult(_Strict):
    """Resposta da IA. Os campos de conteúdo são opcionais para aceitar o "não reconhecido"."""

    model_config = ConfigDict(validate_by_name=True, validate_by_alias=True)

    recognized: bool
    canonical_form: ShortText | None = None
    is_spelling_correction: bool | None = None
    term_type: TermType | None = None
    ipa_us: str | None = Field(default=None, max_length=IPA_MAX)
    senses: list[Sense] | None = Field(default=None, min_length=1)
    occurrence_senses: list[OccurrenceSense] | None = None
    inflections: list[ShortText] | None = Field(default=None, max_length=INFLECTIONS_MAX)
    # `register` colide com `BaseModel.register` (ABC); o JSON usa o alias.
    register_: Register | None = Field(default=None, alias="register")
    cefr_level: CefrLevel | None = None
    frequency: Frequency | None = None
    collocations: list[ShortText] | None = Field(default=None, max_length=COLLOCATIONS_MAX)
    synonyms: list[ShortText] | None = Field(default=None, max_length=SYNONYMS_MAX)
    antonyms: list[ShortText] | None = Field(default=None, max_length=ANTONYMS_MAX)
    common_confusions: list[Confusion] | None = Field(default=None, max_length=CONFUSIONS_MAX)
    example_sentences: list[GeneratedSentence] | None = Field(
        default=None, min_length=EXAMPLE_SENTENCES_MIN, max_length=EXAMPLE_SENTENCES_MAX
    )

    @model_validator(mode="after")
    def _unrecognized_with_correction(self) -> EnrichmentResult:
        # A IA não reconheceu o texto, mas propôs uma grafia: trata-se de correção (RN-005).
        if not self.recognized and self.canonical_form is not None:
            self.recognized = True
            self.is_spelling_correction = True
        return self


_REQUIRED_WHEN_RECOGNIZED = (
    "canonical_form",
    "is_spelling_correction",
    "term_type",
    "ipa_us",
    "senses",
    "inflections",
    "register_",
    "cefr_level",
    "frequency",
    "collocations",
    "synonyms",
    "antonyms",
    "common_confusions",
    "example_sentences",
)

# Campos de controle que não fazem parte do enriquecimento gravado.
_NOT_IN_PAYLOAD = {"recognized", "is_spelling_correction", "occurrence_senses", "example_sentences"}


def enrichment_json_schema() -> dict[str, Any]:
    """Schema enviado ao provedor, numa forma simples: sem `$ref` e sem `null`.

    Campos opcionais são omitidos em vez de nulos. Provedores aceitam só um subconjunto
    de JSON Schema e recusam schemas complexos; a validação completa é a do Pydantic.
    """
    schema = EnrichmentResult.model_json_schema(by_alias=True)
    simplified: dict[str, Any] = _simplify_schema(schema, schema.get("$defs", {}))
    return simplified


_NULL_SCHEMA = {"type": "null"}
_DROPPED_KEYWORDS = {"$defs", "title", "default"}


def _simplify_schema(node: Any, defs: dict[str, Any]) -> Any:
    if isinstance(node, list):
        return [_simplify_schema(item, defs) for item in node]
    if not isinstance(node, dict):
        return node
    if "$ref" in node:
        return _simplify_schema(defs[node["$ref"].rsplit("/", 1)[-1]], defs)
    out: dict[str, Any] = {}
    for key, value in node.items():
        if key in _DROPPED_KEYWORDS:
            continue
        if key == "properties":
            out[key] = {name: _simplify_schema(prop, defs) for name, prop in value.items()}
        else:
            out[key] = _simplify_schema(value, defs)
    any_of = out.pop("anyOf", None)
    if any_of is not None:
        branches = [b for b in any_of if b != _NULL_SCHEMA]
        if len(branches) == 1:
            return {**branches[0], **out}
        out["anyOf"] = branches
    return out


def to_payload(result: EnrichmentResult) -> dict[str, Any]:
    return result.model_dump(mode="json", by_alias=True, exclude=_NOT_IN_PAYLOAD)


@dataclass(frozen=True)
class EnrichmentRequest:
    term_text: str
    occurrence_numbers: tuple[int, ...]


class EnrichmentValidationError(Exception):
    """Mensagem em inglês: volta para a IA na chamada de correção (RN-008)."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def validate_result(raw_json: str, request: EnrichmentRequest) -> EnrichmentResult:
    try:
        result = EnrichmentResult.model_validate_json(raw_json)
    except ValidationError as e:
        raise EnrichmentValidationError(_format_pydantic_errors(e)) from e
    problems = _cross_check(result, request)
    if problems:
        raise EnrichmentValidationError("; ".join(problems))
    return result


def _format_pydantic_errors(error: ValidationError) -> str:
    parts = []
    for err in error.errors(include_url=False):
        loc = ".".join(str(p) for p in err["loc"]) or "response"
        parts.append(f"{loc}: {err['msg']}")
    return "; ".join(parts)


def _cross_check(result: EnrichmentResult, request: EnrichmentRequest) -> list[str]:
    if not result.recognized:
        return []
    missing = [
        EnrichmentResult.model_fields[name].alias or name
        for name in _REQUIRED_WHEN_RECOGNIZED
        if getattr(result, name) is None
    ]
    canonical, senses = result.canonical_form, result.senses
    inflections, sentences = result.inflections, result.example_sentences
    if missing or canonical is None or senses is None or inflections is None or sentences is None:
        return [f"{name} is required when recognized is true" for name in missing]

    problems: list[str] = []
    if not any(c.isalnum() for c in normalize_term(canonical)):
        problems.append("canonical_form must contain letters or digits")
    problems += _check_senses(senses)
    occurrence_problems, used_senses = _check_occurrence_senses(
        result.occurrence_senses or [], len(senses), request
    )
    problems += occurrence_problems
    # RN-002: um sentido fora dos comuns só entra se alguma ocorrência o usa.
    problems += [
        f"sense {i} has is_common=false but no occurrence uses it"
        for i, sense in enumerate(senses, start=1)
        if not sense.is_common and i not in used_senses
    ]
    problems += _check_sentences(sentences, [canonical, *inflections], len(senses))
    return problems


def _check_senses(senses: list[Sense]) -> list[str]:
    problems = []
    common = sum(s.is_common for s in senses)
    if not COMMON_SENSES_MIN <= common <= COMMON_SENSES_MAX:
        problems.append(
            f"senses must have {COMMON_SENSES_MIN} to {COMMON_SENSES_MAX} senses with "
            f"is_common=true (got {common})"
        )
    first_uncommon = next((i for i, s in enumerate(senses) if not s.is_common), len(senses))
    if any(s.is_common for s in senses[first_uncommon:]):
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


def _check_sentences(
    sentences: list[GeneratedSentence], forms: list[str], senses_count: int
) -> list[str]:
    words = {w for form in forms for w in _words(form)}
    problems = []
    for i, sentence in enumerate(sentences):
        if not words & _words(sentence.text):
            problems.append(
                f"example_sentences.{i}: must contain the term or one of its inflections"
            )
        if sentence.sense > senses_count:
            problems.append(
                f"example_sentences.{i}: references sense {sentence.sense}, which does not exist"
            )
    return problems


_WORD = re.compile(r"[^\W_]+(?:'[^\W_]+)*")


def _words(text: str) -> set[str]:
    return set(_WORD.findall(normalize_term(text)))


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
