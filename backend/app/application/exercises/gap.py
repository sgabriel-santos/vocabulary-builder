"""Correção da lacuna, a mesma no `reveal` e na nota (D13: a sugerida tem de coincidir)."""

from collections.abc import Sequence

from app.adapters.db.models import GapSentence
from app.application.review.session import CardParts
from app.domain.exercises import GapCheck, check_gap, expected_display


def gap_spans(gap: GapSentence) -> list[tuple[int, int]]:
    return [(int(a), int(b)) for a, b in gap.parts or []]


def evaluate_gap(
    gap: GapSentence,
    parts: CardParts,
    answer: Sequence[str],
    *,
    hint_used: bool,
    steps: bool,
) -> tuple[list[str], GapCheck]:
    """Partes esperadas e resultado; `answer` já tem o número de partes da frase."""
    expected = expected_display(gap.text or "", gap_spans(gap))
    payload = parts.content.payload
    others = {
        *(gap.other_forms or []),
        payload.get("canonical_form") or "",
        *(payload.get("inflections") or []),
        parts.content.term.text,
    }
    check = check_gap(
        expected,
        {o for o in others if o},
        answer,
        hint_used=hint_used,
        steps=steps,
        language=parts.language,
    )
    return expected, check
