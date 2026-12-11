"""Prompt versionado do enriquecimento (RF-002, RF-019). Independente do provedor."""

import uuid
from dataclasses import dataclass
from datetime import datetime
from functools import cache
from pathlib import Path

from app.domain.enrichment import EnrichmentRequest
from app.domain.languages import Language

_PROMPTS_DIR = Path(__file__).parent / "prompts"
_LANGUAGE_NAMES = {Language.EN: "English", Language.KO: "Korean"}


def prompt_version(language: Language) -> str:
    return f"enrich_term.v3.{language.value}"


@dataclass(frozen=True)
class OccurrenceInput:
    id: uuid.UUID
    original_text: str
    context_sentence: str | None
    captured_at: datetime


@dataclass(frozen=True)
class EnrichmentPrompt:
    system: str
    user: str
    request: EnrichmentRequest
    # Número da ocorrência no prompt → id, para gravar o sentido de cada uma (RN-003).
    occurrence_ids: dict[int, uuid.UUID]


@cache
def system_prompt(language: Language) -> str:
    base = (_PROMPTS_DIR / "enrich_term_v3.md").read_text(encoding="utf-8")
    section = (_PROMPTS_DIR / f"enrich_term_v3.{language.value}.md").read_text(encoding="utf-8")
    return base.replace("{language_name}", _LANGUAGE_NAMES[language]) + "\n" + section


def build_prompt(
    *,
    language: Language,
    term_text: str,
    occurrences: list[OccurrenceInput],
    cefr_level: str,
    interests: str | None,
) -> EnrichmentPrompt:
    with_sentence = sorted(
        (o for o in occurrences if o.context_sentence),
        key=lambda o: (o.captured_at, o.id),
    )
    numbered = dict(enumerate(with_sentence, start=1))

    lines = [
        f"Language: {_LANGUAGE_NAMES[language]}",
        f"Term: {term_text}",
        f"Learner level (CEFR): {cefr_level}",
    ]
    if interests:
        lines.append(f"Learner interests: {interests}")
    if numbered:
        lines.append("Context sentences:")
        lines += [
            f'{n}. (seen as "{o.original_text}") {o.context_sentence}' for n, o in numbered.items()
        ]
    else:
        lines.append("Context sentences: none")

    return EnrichmentPrompt(
        system=system_prompt(language),
        user="\n".join(lines),
        request=EnrichmentRequest(term_text=term_text, occurrence_numbers=tuple(numbered)),
        occurrence_ids={n: o.id for n, o in numbered.items()},
    )


def repair_instruction(validation_error: str) -> str:
    """Mensagem da chamada de correção (RN-008)."""
    return (
        f"Your previous response was invalid: {validation_error}\n"
        "Reply again with the complete, corrected JSON object."
    )
