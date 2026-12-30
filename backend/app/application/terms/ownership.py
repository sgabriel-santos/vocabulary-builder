"""Busca de termo/ocorrência restrita ao usuário (RN-012): de outro usuário = inexistente."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Occurrence, Term
from app.application.terms.dto import OccurrenceView
from app.application.terms.errors import OccurrenceNotFound, TermNotFound
from app.domain.translations import visible_translation


async def get_owned_term(
    db: AsyncSession, user_id: uuid.UUID, term_id: uuid.UUID, *, for_update: bool = False
) -> Term:
    query = select(Term).where(Term.id == term_id, Term.user_id == user_id)
    if for_update:
        query = query.with_for_update().execution_options(populate_existing=True)
    term = await db.scalar(query)
    if term is None:
        raise TermNotFound
    return term


async def get_owned_occurrence(
    db: AsyncSession, user_id: uuid.UUID, term_id: uuid.UUID, occurrence_id: uuid.UUID
) -> Occurrence:
    await get_owned_term(db, user_id, term_id)
    occurrence = await db.scalar(
        select(Occurrence).where(Occurrence.id == occurrence_id, Occurrence.term_id == term_id)
    )
    if occurrence is None:
        raise OccurrenceNotFound
    return occurrence


def occurrence_view(occurrence: Occurrence, translation: str | None) -> OccurrenceView:
    return OccurrenceView(
        id=occurrence.id,
        original_text=occurrence.original_text,
        context_sentence=occurrence.context_sentence,
        source_url=occurrence.source_url,
        source_timestamp_seconds=occurrence.source_timestamp_seconds,
        captured_at=occurrence.captured_at,
        sense_index=occurrence.sense_index,
        context_translation=visible_translation(occurrence.context_sentence, translation),
        source_text_pt=occurrence.source_text_pt,
        source_distinction_pt=occurrence.source_distinction_pt,
    )
