"""Prompts versionados do material de exercícios (RN-005, RN-006, RN-014); sem provedor."""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from functools import cache
from pathlib import Path

from app.domain.exercises import PREVIOUS_GAP_SENTENCES, correct_option
from app.domain.languages import Language
from app.domain.review import AiSentenceSource, OccurrenceSource, SenseContent, select_front

_PROMPTS_DIR = Path(__file__).parent / "prompts"
_LANGUAGE_NAMES = {Language.EN: "English", Language.KO: "Korean"}


class PromptKind(StrEnum):
    DISTRACTORS = "distractors"
    GAP_SENTENCE = "gap_sentence"


_VERSIONS = {PromptKind.DISTRACTORS: "v2", PromptKind.GAP_SENTENCE: "v1"}


@dataclass(frozen=True)
class PreviousGap:
    text: str
    parts: Sequence[str]


@dataclass(frozen=True)
class DistractorsPrompt:
    system: str
    user: str
    term_text: str
    translations: tuple[str, ...]


@dataclass(frozen=True)
class GapPrompt:
    system: str
    user: str
    term_text: str
    canonical_form: str
    existing_sentences: tuple[str, ...]
    sense_index: int


def prompt_version(kind: PromptKind, language: Language) -> str:
    return f"{version_prefix(kind)}{language.value}"


def version_prefix(kind: PromptKind) -> str:
    """Parte da versão comum a todos os idiomas."""
    return f"{kind.value}.{_VERSIONS[kind]}."


@cache
def system_prompt(kind: PromptKind, language: Language) -> str:
    name = f"{kind.value}_{_VERSIONS[kind]}"
    base = (_PROMPTS_DIR / f"{name}.md").read_text(encoding="utf-8")
    section = (_PROMPTS_DIR / f"{name}.{language.value}.md").read_text(encoding="utf-8")
    return base.replace("{language_name}", _LANGUAGE_NAMES[language]) + section


def target_sense_index(
    cursor: int,
    occurrences: Sequence[OccurrenceSource],
    ai_sentences: Sequence[AiSentenceSource],
    ai_forms: Sequence[str],
    sense_count: int,
) -> int:
    """Sentido da próxima frente do rodízio; sem sentido associado ou sem frente, o 0 (RN-006)."""
    front = select_front(cursor, occurrences, ai_sentences, ai_forms)
    index = front.sense_index if front is not None else None
    return index if index is not None and 0 <= index < sense_count else 0


def _sense_line(position: int, sense: SenseContent) -> str:
    return f"{position}. ({sense.part_of_speech}) {sense.definition} — {sense.translation_pt}"


def _term_line(term_text: str, term_type: str | None) -> str:
    return f"Term: {term_text} ({term_type})" if term_type else f"Term: {term_text}"


def build_distractors_prompt(
    *,
    language: Language,
    term_text: str,
    term_type: str | None,
    senses: Sequence[SenseContent],
) -> DistractorsPrompt:
    correct = correct_option(senses, None)
    lines = [
        f"Language: {_LANGUAGE_NAMES[language]}",
        _term_line(term_text, term_type),
        f"Correct option: {correct} ({len(correct)} characters)",
        "Senses (do not use any of these meanings or their synonyms):",
        *(_sense_line(i, s) for i, s in enumerate(senses, start=1)),
    ]
    return DistractorsPrompt(
        system=system_prompt(PromptKind.DISTRACTORS, language),
        user="\n".join(lines),
        term_text=term_text,
        translations=tuple(s.translation_pt for s in senses),
    )


def build_gap_prompt(
    *,
    language: Language,
    term_text: str,
    term_type: str | None,
    canonical_form: str,
    senses: Sequence[SenseContent],
    sense_index: int,
    cefr_level: str,
    interests: str | None,
    avoid_sentences: Sequence[str],
    previous: Sequence[PreviousGap],
) -> GapPrompt:
    """`previous`: frases de lacuna anteriores do cartão, da mais antiga à mais recente."""
    recent = list(previous)[-PREVIOUS_GAP_SENTENCES:]
    others = [_sense_line(i, s) for i, s in enumerate(senses, start=1) if i - 1 != sense_index]
    lines = [
        f"Language: {_LANGUAGE_NAMES[language]}",
        f"Learner level (CEFR): {cefr_level}",
        f"Learner interests: {interests or 'none'}",
        _term_line(term_text, term_type),
        f"Target sense: {_sense_line(sense_index + 1, senses[sense_index]).split('. ', 1)[1]}",
        "Other senses:",
        *(others or ["none"]),
        "Avoid these sentences (do not repeat or paraphrase closely):",
        *(f"- {s}" for s in avoid_sentences),
    ]
    if not avoid_sentences:
        lines.append("none")
    lines.append(
        "Previous gap sentences for this card (vary structure; "
        "if the term can be split, alternate joined/split forms):"
    )
    lines += [f"- {p.text} [parts: {' | '.join(p.parts)}]" for p in recent] or ["none"]
    return GapPrompt(
        system=system_prompt(PromptKind.GAP_SENTENCE, language),
        user="\n".join(lines),
        term_text=term_text,
        canonical_form=canonical_form,
        existing_sentences=(*avoid_sentences, *(p.text for p in previous)),
        sense_index=sense_index,
    )


def repair_instruction(validation_error: str) -> str:
    """Mensagem da chamada de correção (RN-012)."""
    return (
        f"Your previous response was invalid: {validation_error}\n"
        "Reply again with the complete, corrected JSON object."
    )
