import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.application.terms.dto import OccurrenceView
from app.application.terms.ownership import get_owned_occurrence, occurrence_view
from app.domain.terms import validate_occurrence_fields


async def update_occurrence(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    term_id: uuid.UUID,
    occurrence_id: uuid.UUID,
    context_sentence: str | None,
    source_url: str | None,
    source_timestamp: str | None,
) -> OccurrenceView:
    occurrence = await get_owned_occurrence(db, user_id, term_id, occurrence_id)
    fields = validate_occurrence_fields(context_sentence, source_url, source_timestamp)
    occurrence.context_sentence = fields.context_sentence
    occurrence.source_url = fields.source_url
    occurrence.source_timestamp_seconds = fields.source_timestamp_seconds
    await db.flush()
    view = occurrence_view(occurrence)
    await db.commit()
    return view
