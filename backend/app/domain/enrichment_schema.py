"""Schema da resposta da IA por idioma, validação e edição do enriquecimento. Sem I/O."""

import copy
import re
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from app.domain.enrichment import (
    ANTONYMS_MAX,
    COLLOCATIONS_MAX,
    CONFUSIONS_MAX,
    DEFINITION_MAX,
    EXAMPLE_SENTENCES_MAX,
    EXAMPLE_SENTENCES_MIN,
    INFLECTIONS_MAX,
    IPA_MAX,
    PART_OF_SPEECH_MAX,
    SENTENCE_MAX,
    SENTENCE_TRANSLATION_MAX,
    SYNONYMS_MAX,
    TRANSLATION_MAX,
    CefrLevel,
    Confusion,
    EnrichmentErrorCode,
    EnrichmentInputError,
    EnrichmentRequest,
    EnrichmentValidationError,
    Frequency,
    OccurrenceSense,
    Register,
    ShortText,
    _check_occurrence_senses,
    _check_senses,
    _required_text,
)
from app.domain.languages import LANGUAGES, Language
from app.domain.llm_schema import format_validation_errors, simplify_json_schema
from app.domain.terms import TermType, nfc, normalize_term, unify_quotes

USED_FORM_MAX = 100
ROMANIZATION_MAX = 200
SPEECH_FORM_MAX = 50
PRONUNCIATION_MAX = IPA_MAX

_KOREAN_CONJUGATED_POS = {"verb", "adjective"}
_HANGUL = re.compile("[가-힣ᄀ-ᇿ㄰-㆏]")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Sense(_Strict):
    part_of_speech: str = Field(min_length=1, max_length=PART_OF_SPEECH_MAX)
    definition: str = Field(min_length=1, max_length=DEFINITION_MAX)
    definition_pt: str = Field(min_length=1, max_length=DEFINITION_MAX)
    translation_pt: str = Field(min_length=1, max_length=TRANSLATION_MAX)
    is_common: bool


class GeneratedSentence(_Strict):
    text: str = Field(min_length=1, max_length=SENTENCE_MAX)
    translation_pt: str = Field(min_length=1, max_length=SENTENCE_TRANSLATION_MAX)
    sense: int = Field(ge=1, description="1-based index in senses")
    used_form: str = Field(
        min_length=1,
        max_length=USED_FORM_MAX,
        description="The exact form of the term as it appears in text",
    )


class BaseEnrichment(_Strict):
    """Campos de conteúdo opcionais para aceitar o "não reconhecido"."""

    model_config = ConfigDict(validate_by_name=True, validate_by_alias=True)

    recognized: bool
    canonical_form: ShortText | None = None
    is_spelling_correction: bool | None = None
    term_type: TermType | None = None
    senses: list[Sense] | None = Field(default=None, min_length=1)
    occurrence_senses: list[OccurrenceSense] | None = None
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
    def _unrecognized_with_correction(self) -> BaseEnrichment:
        if not self.recognized and self.canonical_form is not None:
            self.recognized = True
            self.is_spelling_correction = True
        return self


class EnglishEnrichment(BaseEnrichment):
    ipa_us: str | None = Field(default=None, max_length=IPA_MAX)
    inflections: list[ShortText] | None = Field(default=None, max_length=INFLECTIONS_MAX)


class KoreanSpeechForms(_Strict):
    informal: str = Field(min_length=1, max_length=SPEECH_FORM_MAX)
    polite: str = Field(min_length=1, max_length=SPEECH_FORM_MAX)
    formal: str = Field(min_length=1, max_length=SPEECH_FORM_MAX)
    informal_past: str | None = Field(default=None, min_length=1, max_length=SPEECH_FORM_MAX)
    polite_past: str | None = Field(default=None, min_length=1, max_length=SPEECH_FORM_MAX)
    formal_past: str | None = Field(default=None, min_length=1, max_length=SPEECH_FORM_MAX)

    def present(self) -> tuple[str, str, str]:
        return (self.informal, self.polite, self.formal)

    def past(self) -> tuple[str | None, str | None, str | None]:
        return (self.informal_past, self.polite_past, self.formal_past)


class SpeechLevel(StrEnum):
    INFORMAL_BANMAL = "informal_banmal"
    POLITE = "polite"
    HONORIFIC = "honorific"


class KoreanEnrichment(BaseEnrichment):
    romanization: str | None = Field(default=None, max_length=ROMANIZATION_MAX)
    speech_forms: KoreanSpeechForms | None = None
    speech_level: SpeechLevel | None = None


RESULT_MODELS: Mapping[Language, type[BaseEnrichment]] = MappingProxyType(
    {Language.EN: EnglishEnrichment, Language.KO: KoreanEnrichment}
)

_COMMON_REQUIRED = (
    "canonical_form",
    "is_spelling_correction",
    "term_type",
    "senses",
    "register_",
    "cefr_level",
    "frequency",
    "collocations",
    "synonyms",
    "antonyms",
    "common_confusions",
    "example_sentences",
)
_LANGUAGE_REQUIRED: Mapping[Language, tuple[str, ...]] = MappingProxyType(
    {Language.EN: ("ipa_us", "inflections"), Language.KO: ("romanization",)}
)

PAYLOAD_EXCLUDE = {"recognized", "is_spelling_correction", "occurrence_senses", "example_sentences"}


def enrichment_json_schema(language: Language) -> dict[str, Any]:
    return simplify_json_schema(RESULT_MODELS[language].model_json_schema(by_alias=True))


def to_payload(result: BaseEnrichment) -> dict[str, Any]:
    return result.model_dump(mode="json", by_alias=True, exclude=PAYLOAD_EXCLUDE)


def pronunciation(payload: Mapping[str, Any], language: Language) -> str | None:
    value = payload.get(LANGUAGES[language].pronunciation_field)
    return value if isinstance(value, str) else None


def validate_result(
    raw_json: str, request: EnrichmentRequest, language: Language
) -> BaseEnrichment:
    try:
        result = RESULT_MODELS[language].model_validate_json(raw_json)
    except ValidationError as e:
        raise EnrichmentValidationError(format_validation_errors(e)) from e
    problems = _cross_check(result, request, language)
    if problems:
        raise EnrichmentValidationError("; ".join(problems))
    return result


def _cross_check(
    result: BaseEnrichment, request: EnrichmentRequest, language: Language
) -> list[str]:
    if language == Language.KO and not _HANGUL.search(request.term_text) and result.recognized:
        return [
            "the term is not Korean text; reply only with recognized false,"
            " without canonical_form (do not translate the term)"
        ]
    if not result.recognized:
        return []
    names = (*_COMMON_REQUIRED, *_LANGUAGE_REQUIRED[language])
    missing = [
        type(result).model_fields[name].alias or name
        for name in names
        if getattr(result, name) is None
    ]
    if missing:
        return [f"{name} is required when recognized is true" for name in missing]
    canonical, senses, sentences = result.canonical_form, result.senses, result.example_sentences
    if canonical is None or senses is None or sentences is None:
        return []

    problems: list[str] = []
    if not any(c.isalnum() for c in normalize_term(canonical)):
        problems.append("canonical_form must contain letters or digits")
    problems += _check_senses([s.is_common for s in senses])
    occurrence_problems, used_senses = _check_occurrence_senses(
        result.occurrence_senses or [], len(senses), request
    )
    problems += occurrence_problems
    problems += [
        f"sense {i} has is_common=false but no occurrence uses it"
        for i, sense in enumerate(senses, start=1)
        if not sense.is_common and i not in used_senses
    ]
    problems += _check_sentences(sentences, len(senses))
    problems += _check_intent_sentences(
        result.occurrence_senses or [], sentences, len(senses), request
    )
    if isinstance(result, KoreanEnrichment):
        problems += _check_korean(result, canonical, senses)
    return problems


def _fold(text: str) -> str:
    return unify_quotes(nfc(text)).casefold()


def _check_sentences(sentences: list[GeneratedSentence], senses_count: int) -> list[str]:
    problems = []
    for i, sentence in enumerate(sentences):
        if _fold(sentence.used_form) not in _fold(sentence.text):
            problems.append(f"example_sentences.{i}: used_form must appear exactly in text")
        if sentence.sense > senses_count:
            problems.append(
                f"example_sentences.{i}: references sense {sentence.sense}, which does not exist"
            )
    return problems


def _check_intent_sentences(
    entries: list[OccurrenceSense],
    sentences: list[GeneratedSentence],
    senses_count: int,
    request: EnrichmentRequest,
) -> list[str]:
    """O sentido pretendido precisa de frase de exemplo para aparecer no cartão (RN-005)."""
    illustrated = {s.sense for s in sentences}
    return [
        f"occurrence {e.occurrence} uses sense {e.sense}, which has no example sentence"
        for e in entries
        if e.occurrence in request.intent_numbers
        and e.sense <= senses_count
        and e.sense not in illustrated
    ]


def _check_korean(result: KoreanEnrichment, canonical: str, senses: list[Sense]) -> list[str]:
    problems = []
    if result.term_type == TermType.PHRASAL_VERB:
        problems.append("phrasal_verb does not apply to Korean")
    needs = any(s.part_of_speech.casefold() in _KOREAN_CONJUGATED_POS for s in senses)
    forms = result.speech_forms
    if needs:
        if forms is None:
            problems.append("speech_forms is required for verbs and adjectives")
        elif None in forms.past():
            problems.append("speech_forms needs the past forms for verbs and adjectives")
        if not normalize_term(canonical).endswith("다"):
            problems.append(
                "canonical_form of a verb or adjective is the dictionary form ending in 다"
            )
    elif forms is not None:
        if all(s.part_of_speech.casefold() == "noun" for s in senses):
            problems.append("speech_forms must be absent for nouns")
        if any(form is not None for form in forms.past()):
            problems.append("speech_forms past forms are only for verbs and adjectives")
        if normalize_term(canonical) not in {normalize_term(f) for f in forms.present()}:
            problems.append(
                "speech_forms of an expression must include canonical_form as one of its levels"
            )
    return problems


# --- Edição (RF-012) ---


@dataclass(frozen=True)
class SensePatch:
    """`index` começa em 0, como em `payload["senses"]`; `None` mantém o valor atual."""

    index: int
    definition: str | None = None
    definition_pt: str | None = None
    translation_pt: str | None = None


@dataclass(frozen=True)
class EnrichmentPatch:
    senses: tuple[SensePatch, ...] = ()
    pronunciation: str | None = None
    term_type: TermType | None = None
    register: Register | None = None


def apply_enrichment_patch(
    payload: dict[str, Any], patch: EnrichmentPatch, language: Language
) -> dict[str, Any]:
    """Devolve um novo payload; não é possível adicionar, remover ou reordenar sentidos."""
    if language == Language.KO and patch.term_type == TermType.PHRASAL_VERB:
        raise EnrichmentInputError(EnrichmentErrorCode.INVALID_TERM_TYPE, "term_type")
    updated = copy.deepcopy(payload)
    senses: list[dict[str, Any]] = updated.get("senses") or []
    for sense_patch in patch.senses:
        if not 0 <= sense_patch.index < len(senses):
            raise EnrichmentInputError(EnrichmentErrorCode.INVALID_SENSE, "senses")
        sense = senses[sense_patch.index]
        if sense_patch.definition is not None:
            sense["definition"] = _required_text(
                sense_patch.definition, "definition", DEFINITION_MAX
            )
        if sense_patch.definition_pt is not None:
            sense["definition_pt"] = _required_text(
                sense_patch.definition_pt, "definition_pt", DEFINITION_MAX
            )
        if sense_patch.translation_pt is not None:
            sense["translation_pt"] = _required_text(
                sense_patch.translation_pt, "translation_pt", TRANSLATION_MAX
            )
    if patch.pronunciation is not None:
        value = patch.pronunciation.strip()
        if len(value) > PRONUNCIATION_MAX:
            raise EnrichmentInputError(
                EnrichmentErrorCode.TOO_LONG, "pronunciation", PRONUNCIATION_MAX
            )
        updated[LANGUAGES[language].pronunciation_field] = value
    if patch.term_type is not None:
        updated["term_type"] = patch.term_type.value
    if patch.register is not None:
        updated["register"] = patch.register.value
    return updated
