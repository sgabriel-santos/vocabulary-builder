"""Prompt versionado da avaliação de frases (RN-004, RN-005). Independente do provedor."""

from collections.abc import Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from app.application.practice.dto import SenseView

PROMPT_VERSION = "evaluate_sentence.v1"
_SYSTEM_PROMPT_FILE = Path(__file__).parent / "prompts" / "evaluate_sentence_v1.md"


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
def system_prompt() -> str:
    return _SYSTEM_PROMPT_FILE.read_text(encoding="utf-8")


def _term_line(term: PromptTerm) -> str:
    senses = "; ".join(f"({s.part_of_speech}) {s.definition_en}" for s in term.senses)
    return f"{term.position}. {term.text} — senses: {senses or 'none'}"


def build_evaluation_prompt(
    terms: Sequence[PromptTerm], text: str, cefr_level: str
) -> EvaluationPrompt:
    lines = [
        f"Learner level (CEFR): {cefr_level}",
        "Terms:",
        *(_term_line(t) for t in sorted(terms, key=lambda t: t.position)),
        "Learner text:",
        "<<<",
        text,
        ">>>",
    ]
    return EvaluationPrompt(system=system_prompt(), user="\n".join(lines))


def repair_instruction(validation_error: str) -> str:
    """Mensagem da chamada de correção (RN-010)."""
    return (
        f"Your previous response was invalid: {validation_error}\n"
        "Reply again with the complete, corrected JSON object."
    )
