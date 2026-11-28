import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.application.terms.ownership import get_owned_occurrence


async def delete_occurrence(
    db: AsyncSession, *, user_id: uuid.UUID, term_id: uuid.UUID, occurrence_id: uuid.UUID
) -> None:
    # O termo permanece mesmo sem ocorrências (RN-009).
    occurrence = await get_owned_occurrence(db, user_id, term_id, occurrence_id)
    await db.delete(occurrence)
    await db.commit()
