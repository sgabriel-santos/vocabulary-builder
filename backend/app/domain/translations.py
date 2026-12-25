"""Tradução das frases de contexto: saída da IA e exibição. Sem I/O."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.domain.llm_schema import format_validation_errors, simplify_json_schema
from app.domain.terms import collapse_ws, nfc

CONTEXT_TRANSLATION_MAX = 2000
MAX_FAILED_DAYS = 3


class ContextTranslationOut(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    translation_pt: str = Field(min_length=1, max_length=CONTEXT_TRANSLATION_MAX)


class TranslationValidationError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def context_translation_json_schema() -> dict[str, Any]:
    return simplify_json_schema(ContextTranslationOut.model_json_schema())


def validate_context_translation(raw: str) -> str:
    try:
        out = ContextTranslationOut.model_validate_json(raw)
    except ValidationError as e:
        raise TranslationValidationError(format_validation_errors(e)) from e
    return nfc(out.translation_pt)


def visible_translation(sentence: str | None, translation: str | None) -> str | None:
    """RN-010: tradução igual à frase fica guardada, mas não aparece."""
    if not sentence or not translation:
        return None
    if collapse_ws(sentence).casefold() == collapse_ws(translation).casefold():
        return None
    return translation
