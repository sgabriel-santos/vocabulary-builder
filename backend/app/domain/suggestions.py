"""Captura escrevendo em português: texto de entrada e resposta da IA. Sem I/O."""

from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.domain.enrichment_schema import _HANGUL, ROMANIZATION_MAX, SpeechLevel
from app.domain.languages import Language
from app.domain.llm_schema import format_validation_errors, simplify_json_schema
from app.domain.terms import (
    TERM_MAX,
    TermErrorCode,
    TermValidationError,
    collapse_ws,
    nfc,
    validate_term_text,
)

SOURCE_TEXT_MAX = 100
EXPLANATION_MAX = 200
DISTINCTION_MAX = 60
SUGGESTIONS_MAX = 3


class SourceTextInvalid(Exception):
    pass


class SuggestionValidationError(Exception):
    """Mensagem em inglês, devolvida à IA na correção; nunca repete o texto digitado (RN-010)."""


class SuggestionOutcome(StrEnum):
    SUGGESTIONS = "suggestions"
    UNRECOGNIZED = "unrecognized"
    FULL_SENTENCE = "full_sentence"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Suggestion(_Strict):
    expression: str = Field(min_length=1, max_length=TERM_MAX)
    explanation_pt: str | None = Field(default=None, max_length=EXPLANATION_MAX)
    distinction_pt: str | None = Field(default=None, max_length=DISTINCTION_MAX)


class KoreanSuggestion(Suggestion):
    romanization: str = Field(min_length=1, max_length=ROMANIZATION_MAX)
    speech_level: SpeechLevel | None = None


class SuggestionResult[S: Suggestion](_Strict):
    outcome: SuggestionOutcome
    suggestions: list[S] = Field(max_length=SUGGESTIONS_MAX)


RESULT_MODELS: Mapping[Language, type[SuggestionResult[Any]]] = MappingProxyType(
    {Language.EN: SuggestionResult[Suggestion], Language.KO: SuggestionResult[KoreanSuggestion]}
)


def validate_source_text(raw: str) -> str:
    text = collapse_ws(raw)
    if len(text) > SOURCE_TEXT_MAX or not any(c.isalnum() for c in text):
        raise SourceTextInvalid
    return text


def validate_distinction(raw: str | None) -> str | None:
    text = nfc(raw or "").strip()
    if len(text) > DISTINCTION_MAX:
        raise TermValidationError(TermErrorCode.TOO_LONG, "distinction", DISTINCTION_MAX)
    return text or None


def suggestion_json_schema(language: Language) -> dict[str, Any]:
    return simplify_json_schema(RESULT_MODELS[language].model_json_schema())


def validate_suggestions(raw_json: str, language: Language) -> SuggestionResult[Any]:
    try:
        result = RESULT_MODELS[language].model_validate_json(raw_json)
    except ValidationError as e:
        raise SuggestionValidationError(format_validation_errors(e)) from e

    if result.outcome != SuggestionOutcome.SUGGESTIONS:
        if result.suggestions:
            raise SuggestionValidationError(
                f"suggestions must be empty when outcome is {result.outcome}"
            )
        return result

    unique: dict[str, Suggestion] = {}
    for i, suggestion in enumerate(result.suggestions):
        field = f"suggestions.{i}.expression"
        try:
            _, suggestion.expression, normalized = validate_term_text(suggestion.expression)
        except TermValidationError as e:
            raise SuggestionValidationError(f"{field}: {e.code}") from e
        if language == Language.KO and not _HANGUL.search(suggestion.expression):
            raise SuggestionValidationError(f"{field}: must be written in Hangul")
        suggestion.explanation_pt = suggestion.explanation_pt or None
        suggestion.distinction_pt = suggestion.distinction_pt or None
        unique.setdefault(normalized, suggestion)

    result.suggestions = list(unique.values())
    _check_options(result.suggestions)
    return result


def _check_options(suggestions: list[Suggestion]) -> None:
    if not suggestions:
        raise SuggestionValidationError("suggestions is required when outcome is suggestions")
    if len(suggestions) == 1:
        if suggestions[0].explanation_pt is None:
            raise SuggestionValidationError(
                "explanation_pt is required when there is a single suggestion"
            )
        suggestions[0].distinction_pt = None
        return
    distinctions = [s.distinction_pt.casefold() for s in suggestions if s.distinction_pt]
    if len(distinctions) < len(suggestions):
        raise SuggestionValidationError(
            "distinction_pt is required in every suggestion when there is more than one"
        )
    if len(set(distinctions)) < len(distinctions):
        raise SuggestionValidationError("distinction_pt must be different in each suggestion")
