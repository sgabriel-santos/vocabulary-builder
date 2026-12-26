"""Saída da IA para distratores e frases de lacuna: schemas e validação. Sem I/O."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from app.domain.enrichment import SENTENCE_MAX, SENTENCE_TRANSLATION_MAX, TRANSLATION_MAX
from app.domain.exercises import (
    DISTRACTOR_COUNT,
    GAP_ANSWER_MAX,
    GAP_PARTS_MAX,
    GAP_PARTS_MIN,
    length_gives_away,
    normalize_answer,
    short_translation,
)
from app.domain.languages import Language
from app.domain.llm_schema import format_validation_errors, simplify_json_schema
from app.domain.terms import nfc, normalize_term, unify_quotes

GAP_PART_MAX = 60
OTHER_FORMS_MAX = 6


_Option = Annotated[str, StringConstraints(min_length=1, max_length=TRANSLATION_MAX)]
_Part = Annotated[str, StringConstraints(min_length=1, max_length=GAP_PART_MAX)]
_Form = Annotated[str, StringConstraints(min_length=1, max_length=GAP_ANSWER_MAX)]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class DistractorsOut(_Strict):
    distractors: list[_Option] = Field(min_length=DISTRACTOR_COUNT, max_length=DISTRACTOR_COUNT)


class GapSentenceOut(_Strict):
    sentence: str = Field(min_length=1, max_length=SENTENCE_MAX)
    parts: list[_Part] = Field(min_length=GAP_PARTS_MIN, max_length=GAP_PARTS_MAX)
    translation_pt: str = Field(min_length=1, max_length=SENTENCE_TRANSLATION_MAX)
    translation_term: str = Field(min_length=1, max_length=SENTENCE_TRANSLATION_MAX)
    dictionary_form: str = Field(min_length=1, max_length=GAP_ANSWER_MAX)
    other_forms: list[_Form] = Field(max_length=OTHER_FORMS_MAX)


class ExerciseValidationError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


@dataclass(frozen=True)
class ValidatedGapSentence:
    text: str
    parts: tuple[tuple[int, int], ...]
    other_forms: tuple[str, ...]
    translation_pt: str
    translation_highlight: tuple[int, int]


def distractors_json_schema() -> dict[str, Any]:
    return simplify_json_schema(DistractorsOut.model_json_schema())


def gap_sentence_json_schema() -> dict[str, Any]:
    return simplify_json_schema(GapSentenceOut.model_json_schema())


def _key(text: str) -> str:
    return normalize_answer(text, Language.EN)


def validate_distractors(raw: str, *, term_text: str, translations: Sequence[str]) -> list[str]:
    try:
        out = DistractorsOut.model_validate_json(raw)
    except ValidationError as e:
        raise ExerciseValidationError(format_validation_errors(e)) from e
    items = out.distractors
    keys = [_key(x) for x in items]
    if any(not k for k in keys) or len(set(keys)) != len(keys):
        raise ExerciseValidationError("distractors must be distinct and not empty")
    forbidden = {_key(term_text)}
    for translation in translations:
        forbidden.add(_key(translation))
        forbidden.update(_key(piece) for piece in re.split(r"[,;]", translation))
    forbidden.discard("")
    for item, key in zip(items, keys, strict=True):
        if re.search(r"[,;]", item):
            raise ExerciseValidationError(
                f"distractor {item!r} must be a single short alternative, without commas"
            )
        if key in forbidden:
            raise ExerciseValidationError(
                f"distractor {item!r} is a translation or the term itself"
            )
    # Referência: o primeiro sentido, que é o da opção certa quando nenhum está em destaque.
    correct = short_translation(translations[0]) if translations else ""
    if correct and length_gives_away(correct, items):
        raise ExerciseValidationError(
            f"the length gives the answer away: the correct option {correct!r} has "
            f"{len(correct)} characters; write distractors of about that length"
        )
    return items


def _locate(haystack: str, part: str, start: int, language: Language) -> tuple[int, int] | None:
    needle = unify_quotes(part)
    if language == Language.KO:
        index = haystack.find(needle, start)
        return None if index < 0 else (index, index + len(needle))
    match = re.compile(rf"(?<!\w){re.escape(needle)}(?!\w)").search(haystack, start)
    return None if match is None else (match.start(), match.end())


_HANGUL_FIRST, _HANGUL_LAST, _SYLLABLES_PER_INITIAL = 0xAC00, 0xD7A3, 588


def _initial(word: str) -> int | None:
    """Consoante inicial da 1ª sílaba; só ela, porque o radical irregular muda a sílaba
    (듣다 → 들어요, 덥다 → 더워요) mas mantém a inicial."""
    first = nfc(word)[:1]
    if not first or not _HANGUL_FIRST <= ord(first) <= _HANGUL_LAST:
        return None
    return (ord(first) - _HANGUL_FIRST) // _SYLLABLES_PER_INITIAL


def _foreign_ko_word(parts: Sequence[str], term_forms: Sequence[str]) -> str | None:
    """Palavra de uma parte que não é forma do termo (o advérbio em "마음에 쏙 들어요")."""
    initials = {_initial(w) for form in term_forms for w in form.split()} - {None}
    for part in parts:
        for word in part.split():
            initial = _initial(word)
            if initial is not None and initial not in initials:
                return word
    return None


_PLACEHOLDERS = {"one's", "someone", "someone's", "something", "sb", "sth", "oneself"}


def _missing_last_word(parts: Sequence[str], canonical_form: str) -> str | None:
    """Última palavra da expressão fora das partes ("flow" em "go | with | the").

    Ela pode estar em qualquer parte: "make your mind up" põe "mind" antes de "up".

    Numa expressão de várias palavras, a última quase nunca flexiona; só a primeira
    ("go" → "went"). Um marcador como "one's" é trocado na frase e fica visível.
    """
    words = unify_quotes(canonical_form).casefold().split()
    if len(words) < 2 or words[-1] in _PLACEHOLDERS:
        return None
    hidden = {w for part in parts for w in unify_quotes(part).casefold().split()}
    return None if words[-1] in hidden else words[-1]


def validate_gap_sentence(
    raw: str,
    *,
    language: Language,
    term_text: str,
    canonical_form: str,
    existing_sentences: Sequence[str],
) -> ValidatedGapSentence:
    try:
        out = GapSentenceOut.model_validate_json(raw)
    except ValidationError as e:
        raise ExerciseValidationError(format_validation_errors(e)) from e

    haystack = unify_quotes(out.sentence)
    positions: list[tuple[int, int]] = []
    cursor = 0
    for i, part in enumerate(out.parts):
        found = _locate(haystack, part, cursor, language)
        if found is None:
            after = "" if i == 0 else f" after parts[{i - 1}]"
            raise ExerciseValidationError(f"parts[{i}] not found in sentence{after}")
        positions.append(found)
        cursor = found[1]

    outside = "".join(
        out.sentence[a:b]
        for a, b in zip(
            [0, *(end for _, end in positions)],
            [*(start for start, _ in positions), len(out.sentence)],
            strict=True,
        )
    )
    if not normalize_answer(outside, language):
        raise ExerciseValidationError("parts must not cover the whole sentence")

    if language == Language.EN:
        missing = _missing_last_word(out.parts, canonical_form)
        if missing is not None:
            raise ExerciseValidationError(
                f"the parts must hide the whole term, but {missing!r} is not in any part: "
                "keep words that always go together in one part"
            )
    if language == Language.KO:
        foreign = _foreign_ko_word(out.parts, (term_text, canonical_form))
        if foreign is not None:
            raise ExerciseValidationError(
                f"parts contain {foreign!r}, which is not a form of the term: hide only the "
                "term, keep other words visible (split the term into parts if needed)"
            )

    # Busca sem casefold no texto: casefold muda o tamanho de alguns caracteres ("ß" → "ss").
    term_match = re.search(re.escape(out.translation_term), out.translation_pt, re.IGNORECASE)
    if term_match is None:
        raise ExerciseValidationError("translation_term must appear in translation_pt")

    accepted = {normalize_term(canonical_form), normalize_term(term_text)}
    if normalize_term(out.dictionary_form) not in accepted:
        raise ExerciseValidationError("dictionary_form must be the term")

    sentence_key = normalize_answer(out.sentence, language)
    if any(normalize_answer(s, language) == sentence_key for s in existing_sentences):
        raise ExerciseValidationError("sentence repeats an existing sentence")

    others = tuple(dict.fromkeys(out.other_forms))
    return ValidatedGapSentence(
        text=out.sentence,
        parts=tuple(positions),
        other_forms=others,
        translation_pt=out.translation_pt,
        translation_highlight=term_match.span(),
    )
