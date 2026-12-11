"""Registro de idiomas de estudo e regras puras por idioma. Sem I/O."""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Any

from app.domain.enrichment import CefrLevel, EnrichmentErrorCode, EnrichmentInputError
from app.domain.review import (
    NEW_PER_DAY_MAX,
    NEW_PER_DAY_MIN,
    REVIEWS_PER_DAY_MAX,
    REVIEWS_PER_DAY_MIN,
    ReviewErrorCode,
    ReviewInputError,
)

LANGUAGE_CODE_MAX = 8
DEFAULT_LANGUAGE_CEFR = CefrLevel.A1
DEFAULT_LANGUAGE_NEW_CARDS_PER_DAY = 10
DEFAULT_LANGUAGE_REVIEWS_PER_DAY = 100


class Language(StrEnum):
    EN = "en"
    KO = "ko"


DEFAULT_LANGUAGE = Language.EN


@dataclass(frozen=True)
class LanguageSpec:
    code: Language
    name_pt: str
    pronunciation_field: str


LANGUAGES: Mapping[Language, LanguageSpec] = MappingProxyType(
    {
        Language.EN: LanguageSpec(Language.EN, "Inglês", "ipa_us"),
        Language.KO: LanguageSpec(Language.KO, "Coreano", "romanization"),
    }
)


class LanguageErrorCode(StrEnum):
    INVALID_LANGUAGE = "invalid_language"


# Não pode ser frozen: o Python atribui __traceback__ à exceção.
@dataclass(eq=False)
class LanguageInputError(Exception):
    code: LanguageErrorCode
    field: str | None = None

    def __post_init__(self) -> None:
        super().__init__(self.code, self.field)


def parse_language(value: str) -> Language:
    try:
        return Language(value)
    except ValueError:
        raise LanguageInputError(LanguageErrorCode.INVALID_LANGUAGE, "language") from None


def displayed_definition(sense: Mapping[str, Any], level: CefrLevel) -> str:
    """Definição pelo nível atual (RN-007): pt-BR em A1/A2, idioma estudado do B1 em diante."""
    pt = sense.get("definition_pt") or None
    target = sense.get("definition") or None
    preferred, other = (pt, target) if level in {CefrLevel.A1, CefrLevel.A2} else (target, pt)
    return str(preferred or other or "")


@dataclass(frozen=True)
class LanguageSettings:
    cefr_level: CefrLevel = DEFAULT_LANGUAGE_CEFR
    new_cards_per_day: int = DEFAULT_LANGUAGE_NEW_CARDS_PER_DAY
    reviews_per_day: int = DEFAULT_LANGUAGE_REVIEWS_PER_DAY


def validate_language_settings(
    *, cefr_level: str, new_cards_per_day: int, reviews_per_day: int
) -> LanguageSettings:
    try:
        level = CefrLevel(cefr_level)
    except ValueError:
        raise EnrichmentInputError(EnrichmentErrorCode.INVALID_CEFR, "cefr_level") from None
    if not NEW_PER_DAY_MIN <= new_cards_per_day <= NEW_PER_DAY_MAX:
        raise ReviewInputError(ReviewErrorCode.INVALID_NEW_PER_DAY, "new_cards_per_day")
    if not REVIEWS_PER_DAY_MIN <= reviews_per_day <= REVIEWS_PER_DAY_MAX:
        raise ReviewInputError(ReviewErrorCode.INVALID_REVIEWS_PER_DAY, "reviews_per_day")
    return LanguageSettings(level, new_cards_per_day, reviews_per_day)
