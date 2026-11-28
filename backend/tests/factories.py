"""Montagem de cenários via ORM, sem passar pelos casos de uso."""

from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Occurrence, Term, User
from app.domain.terms import TermOrigin, display_text, normalize_term

DEFAULT_CREATED_AT = datetime(2025, 12, 1, 12, tzinfo=UTC)


async def make_term(
    db: AsyncSession,
    user: User,
    text: str,
    *,
    notes: str | None = None,
    origin: TermOrigin = TermOrigin.MANUAL,
    created_at: datetime = DEFAULT_CREATED_AT,
    occurrences: list[datetime] | int = 0,
    context_sentence: str | None = None,
) -> Term:
    """Cria um termo; `occurrences` é a quantidade ou a lista de `captured_at`."""
    term = Term(
        user_id=user.id,
        text=display_text(text),
        normalized_text=normalize_term(text),
        notes=notes,
        origin=origin,
        created_at=created_at,
        updated_at=created_at,
    )
    db.add(term)
    await db.flush()
    captured = [created_at] * occurrences if isinstance(occurrences, int) else occurrences
    db.add_all(
        Occurrence(
            term_id=term.id,
            original_text=text.strip(),
            context_sentence=context_sentence,
            captured_at=at,
        )
        for at in captured
    )
    await db.flush()
    return term
