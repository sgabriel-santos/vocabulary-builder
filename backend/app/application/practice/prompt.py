"""Prompt versionado da avaliação de frases (RN-004, RN-005). Independente do provedor."""

from collections.abc import Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from app.application.practice.dto import SenseView
from app.domain.languages import Language

_PROMPTS_DIR = Path(__file__).parent / "prompts"
_LANGUAGE_NAMES = {Language.EN: "English", Language.KO: "Korean"}


def prompt_version(language: Language) -> str:
    return f"evaluate_sentence.v2.{language.value}"


@dataclass(frozen=True)
class PromptTerm:
    position: int
    text: str
    senses: Sequence[SenseView]


@dataclass(frozen=True)
class EvaluationPrompt:
    system: str
    user: str


@cache
def system_prompt(language: Language) -> str:
    base = (_PROMPTS_DIR / "evaluate_sentence_v2.md").read_text(encoding="utf-8")
    section = (_PROMPTS_DIR / f"evaluate_sentence_v2.{language.value}.md").read_text(
        encoding="utf-8"
    )
    return base.replace("{language_name}", _LANGUAGE_NAMES[language]) + section


def _term_line(term: PromptTerm) -> str:
    senses = "; ".join(f"({s.part_of_speech}) {s.definition}" for s in term.senses)
    return f"{term.position}. {term.text} — senses: {senses or 'none'}"


def build_evaluation_prompt(
    language: Language, terms: Sequence[PromptTerm], text: str, cefr_level: str
) -> EvaluationPrompt:
    lines = [
        f"Language: {_LANGUAGE_NAMES[language]}",
        f"Learner level (CEFR): {cefr_level}",
        "Terms:",
        *(_term_line(t) for t in sorted(terms, key=lambda t: t.position)),
        "Learner text:",
        "<<<",
        text,
        ">>>",
    ]
    return EvaluationPrompt(system=system_prompt(language), user="\n".join(lines))


def repair_instruction(validation_error: str) -> str:
    """Mensagem da chamada de correção (RN-010)."""
    return (
        f"Your previous response was invalid: {validation_error}\n"
        "Reply again with the complete, corrected JSON object."
    )
