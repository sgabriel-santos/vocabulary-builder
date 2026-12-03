"""Prompt versionado do enriquecimento (RF-002, RF-019). Independente do provedor."""

import uuid
from dataclasses import dataclass
from datetime import datetime
from functools import cache
from pathlib import Path

from app.domain.enrichment import EnrichmentRequest

PROMPT_VERSION = "enrich_term.v1"
_SYSTEM_PROMPT_FILE = Path(__file__).parent / "prompts" / "enrich_term_v1.md"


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
def system_prompt() -> str:
    return _SYSTEM_PROMPT_FILE.read_text(encoding="utf-8")


def build_prompt(
    *,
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

    lines = [f"Term: {term_text}", f"Learner level (CEFR): {cefr_level}"]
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
        system=system_prompt(),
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
