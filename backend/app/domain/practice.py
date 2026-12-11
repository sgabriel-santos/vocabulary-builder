"""Regras puras da prática de frases: sorteio, texto, avaliação da IA e gravação. Sem I/O."""

import random
import uuid
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from app.domain.llm_schema import format_validation_errors, simplify_json_schema
from app.domain.review import Mastery
from app.domain.terms import nfc

TERM_COUNT_MIN = 1
TERM_COUNT_MAX = 4
RECENT_ROUNDS = 3
ATTEMPT_TEXT_MAX = 400

SENSE_USED_MAX = 200
EXPLANATION_MAX = 300
CORRECTIONS_MAX = 3
CORRECTION_TEXT_MAX = 400
SUGGESTED_TEXT_MAX = 600
COMMENT_MAX = 400

# --- Sorteio (RN-001 a RN-003) ---

MASTERY_WEIGHTS = MappingProxyType(
    {Mastery.LEECH: 3, Mastery.LEARNING: 2, Mastery.REVIEW: 2, Mastery.MASTERED: 1}
)
ELIGIBLE_MASTERY = frozenset(MASTERY_WEIGHTS)


@dataclass(frozen=True)
class DrawCandidate:
    term_id: uuid.UUID
    mastery: Mastery


def weighted_sample(
    candidates: Sequence[DrawCandidate], k: int, rng: random.Random
) -> list[DrawCandidate]:
    """Amostra ponderada sem reposição (Efraimidis-Spirakis: as `k` maiores chaves `u^(1/w)`)."""
    if k <= 0:
        return []
    keyed = sorted(
        candidates,
        key=lambda c: rng.random() ** (1 / MASTERY_WEIGHTS[c.mastery]),
        reverse=True,
    )
    return keyed[:k]


def draw_terms(
    candidates: Sequence[DrawCandidate],
    count: int,
    recent_ids: Collection[uuid.UUID],
    exclude_ids: Collection[uuid.UUID],
    rng: random.Random,
) -> list[DrawCandidate]:
    """Sorteia até `count` termos; os recentes só completam as vagas que faltam (RN-002).

    Pode devolver menos que `count` quando faltam candidatos (RN-003).
    """
    seen: set[uuid.UUID] = set()
    pool: list[DrawCandidate] = []
    for c in candidates:
        if c.term_id in exclude_ids or c.term_id in seen or c.mastery not in ELIGIBLE_MASTERY:
            continue
        seen.add(c.term_id)
        pool.append(c)
    primary = [c for c in pool if c.term_id not in recent_ids]
    picked = weighted_sample(primary, count, rng)
    if len(picked) < count:
        fallback = [c for c in pool if c.term_id in recent_ids]
        picked += weighted_sample(fallback, count - len(picked), rng)
    return picked


# --- Texto da tentativa (FRD §5.1) ---


class PracticeErrorCode(StrEnum):
    TEXT_REQUIRED = "text_required"
    TOO_LONG = "too_long"


# Não pode ser frozen: o Python atribui __traceback__ à exceção.
@dataclass(eq=False)
class PracticeInputError(Exception):
    code: PracticeErrorCode
    field: str | None = None
    max: int | None = None

    def __post_init__(self) -> None:
        super().__init__(self.code, self.field, self.max)


def validate_attempt_text(text: str) -> str:
    cleaned = nfc(text).strip()
    if not cleaned:
        raise PracticeInputError(PracticeErrorCode.TEXT_REQUIRED, "text", ATTEMPT_TEXT_MAX)
    if len(cleaned) > ATTEMPT_TEXT_MAX:
        raise PracticeInputError(PracticeErrorCode.TOO_LONG, "text", ATTEMPT_TEXT_MAX)
    return cleaned


# --- Avaliação da IA (RN-004, RN-010) ---


class TermVerdict(StrEnum):
    GOOD = "good"
    AWKWARD = "awkward"
    WRONG = "wrong"


class Naturalness(StrEnum):
    NATURAL = "natural"
    AWKWARD = "awkward"
    FORCED = "forced"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class TermAssessment(_Strict):
    term: int = Field(ge=1, description="1-based number of the term in the request")
    verdict: TermVerdict
    sense_used: str | None = Field(default=None, max_length=SENSE_USED_MAX)
    explanation_pt: str | None = Field(default=None, max_length=EXPLANATION_MAX)

    @field_validator("sense_used", "explanation_pt")
    @classmethod
    def _blank_as_none(cls, value: str | None) -> str | None:
        return value or None


class Correction(_Strict):
    original: str = Field(min_length=1, max_length=CORRECTION_TEXT_MAX)
    corrected: str = Field(min_length=1, max_length=CORRECTION_TEXT_MAX)
    explanation_pt: str = Field(min_length=1, max_length=EXPLANATION_MAX)


class SentenceEvaluation(_Strict):
    terms: list[TermAssessment] = Field(min_length=TERM_COUNT_MIN, max_length=TERM_COUNT_MAX)
    corrections: list[Correction] = Field(max_length=CORRECTIONS_MAX)
    suggested_text: str = Field(min_length=1, max_length=SUGGESTED_TEXT_MAX)
    naturalness: Naturalness
    comment_pt: str = Field(min_length=1, max_length=COMMENT_MAX)


class EvaluationValidationError(Exception):
    """Mensagem em inglês: volta para a IA na chamada de correção (RN-010)."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def evaluation_json_schema() -> dict[str, Any]:
    return simplify_json_schema(SentenceEvaluation.model_json_schema())


def validate_evaluation(raw_json: str, term_count: int) -> SentenceEvaluation:
    """Valida a resposta e devolve os termos ordenados pelo número."""
    try:
        evaluation = SentenceEvaluation.model_validate_json(raw_json)
    except ValidationError as e:
        raise EvaluationValidationError(format_validation_errors(e)) from e
    problems = _cross_check(evaluation, term_count)
    if problems:
        raise EvaluationValidationError("; ".join(problems))
    ordered = sorted(evaluation.terms, key=lambda t: t.term)
    return evaluation.model_copy(update={"terms": ordered})


def _cross_check(evaluation: SentenceEvaluation, term_count: int) -> list[str]:
    problems = []
    expected = set(range(1, term_count + 1))
    seen: set[int] = set()
    for i, assessment in enumerate(evaluation.terms):
        if assessment.term not in expected:
            problems.append(
                f"terms.{i}: term {assessment.term} does not exist "
                f"(the request has {term_count} terms)"
            )
        elif assessment.term in seen:
            problems.append(f"term {assessment.term} appears more than once in terms")
        seen.add(assessment.term)
        if assessment.verdict != TermVerdict.GOOD and assessment.explanation_pt is None:
            problems.append(
                f"terms.{i}: explanation_pt is required when verdict is {assessment.verdict}"
            )
    problems += [f"term {n} is missing from terms" for n in sorted(expected - seen)]
    return problems


# --- Gravação (RN-012, blueprint §6.5) ---


class RecordingFormat(StrEnum):
    MP4 = "audio/mp4"
    WEBM = "audio/webm"
    OGG = "audio/ogg"

    @property
    def extension(self) -> str:
        return _EXTENSIONS[self]


_EXTENSIONS = {RecordingFormat.MP4: "m4a", RecordingFormat.WEBM: "webm", RecordingFormat.OGG: "ogg"}


class RecordingUnsupported(Exception):
    """Tipo fora da lista ou bytes que não batem com a assinatura do tipo."""


def parse_recording_mime(content_type: str | None) -> RecordingFormat:
    """Tipo base, sem parâmetros (`audio/webm;codecs=opus` → `audio/webm`)."""
    base = (content_type or "").split(";", 1)[0].strip().lower()
    try:
        return RecordingFormat(base)
    except ValueError:
        raise RecordingUnsupported(base) from None


def matches_signature(mime: RecordingFormat, data: bytes) -> bool:
    match mime:
        case RecordingFormat.MP4:
            return data[4:8] == b"ftyp"
        case RecordingFormat.WEBM:
            return data[:4] == b"\x1a\x45\xdf\xa3"
        case RecordingFormat.OGG:
            return data[:4] == b"OggS"


def recording_key(user_id: uuid.UUID, recording_id: uuid.UUID, mime: str) -> str:
    """Chave relativa ao diretório de áudio; `mime` é o tipo base gravado na tentativa."""
    return f"recordings/{user_id}/{recording_id}.{RecordingFormat(mime).extension}"
