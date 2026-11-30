import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Occurrence
from app.application.terms.dto import TermDetail
from app.application.terms.ownership import get_owned_term, occurrence_view


async def get_term(db: AsyncSession, *, user_id: uuid.UUID, term_id: uuid.UUID) -> TermDetail:
    term = await get_owned_term(db, user_id, term_id)
    occurrences = await db.scalars(
        select(Occurrence)
        .where(Occurrence.term_id == term.id)
        .order_by(Occurrence.captured_at.desc(), Occurrence.id.desc())
    )
    return TermDetail(
        id=term.id,
        text=term.text,
        notes=term.notes,
        created_at=term.created_at,
        occurrences=[occurrence_view(o) for o in occurrences],
    )
