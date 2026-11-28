import uuid

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Term
from app.application.terms.errors import TermNotFound


async def delete_term(db: AsyncSession, *, user_id: uuid.UUID, term_id: uuid.UUID) -> None:
    # As ocorrências saem pelo ON DELETE CASCADE do banco.
    deleted = await db.scalar(
        delete(Term).where(Term.id == term_id, Term.user_id == user_id).returning(Term.id)
    )
    if deleted is None:
        raise TermNotFound
    await db.commit()
