import enum
import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Term
from app.application.terms.dto import TermDetail, TermRef
from app.application.terms.errors import TermConflict
from app.application.terms.get_term import get_term
from app.application.terms.ownership import get_owned_term
from app.domain.terms import NOTES_MAX, validate_optional_text, validate_term_text

_UNIQUE_NORMALIZED = "uq_terms_user_id_normalized_text"


class Unset(enum.Enum):
    """Campo ausente no PATCH (diferente de `None`, que limpa ou é inválido)."""

    UNSET = enum.auto()


UNSET = Unset.UNSET


async def _find_by_normalized(
    db: AsyncSession, user_id: uuid.UUID, normalized: str, exclude_id: uuid.UUID
) -> Term | None:
    return await db.scalar(
        select(Term).where(
            Term.user_id == user_id, Term.normalized_text == normalized, Term.id != exclude_id
        )
    )


async def update_term(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    term_id: uuid.UUID,
    term_raw: str | Unset | None = UNSET,
    notes_raw: str | Unset | None = UNSET,
) -> TermDetail:
    term = await get_owned_term(db, user_id, term_id)
    normalized: str | None = None
    if term_raw is not UNSET:
        _, display, normalized = validate_term_text(term_raw)
        if normalized != term.normalized_text:
            other = await _find_by_normalized(db, user_id, normalized, term.id)
            if other is not None:
                raise TermConflict(TermRef(other.id, other.text))
        term.text, term.normalized_text = display, normalized
    if notes_raw is not UNSET:
        term.notes = validate_optional_text(notes_raw, "notes", NOTES_MAX)

    try:
        await db.commit()
    except IntegrityError as exc:
        # Corrida: outro termo com o mesmo normalizado foi criado depois da checagem acima.
        await db.rollback()
        if normalized is not None and _UNIQUE_NORMALIZED in str(exc.orig):
            other = await _find_by_normalized(db, user_id, normalized, term_id)
            if other is not None:
                raise TermConflict(TermRef(other.id, other.text)) from exc
        raise
    return await get_term(db, user_id=user_id, term_id=term_id)
