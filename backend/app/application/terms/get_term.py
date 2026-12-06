import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Card, ExampleSentence, Occurrence, Term, TermEnrichment
from app.application.review.cards import card_review_view
from app.application.review.settings import get_review_settings
from app.application.terms.dto import (
    EnrichmentView,
    MergeProposalView,
    SentenceView,
    TermDetail,
)
from app.application.terms.ownership import get_owned_term, occurrence_view
from app.domain.enrichment import SentenceOrigin


async def _merge_proposal(db: AsyncSession, term: Term) -> MergeProposalView | None:
    if term.merge_target_id is None:
        return None
    row = (
        await db.execute(
            select(Term.id, Term.text, TermEnrichment.edited_by_user)
            .outerjoin(TermEnrichment, TermEnrichment.term_id == Term.id)
            .where(Term.id == term.merge_target_id)
        )
    ).one_or_none()
    if row is None:
        return None
    return MergeProposalView(id=row.id, text=row.text, target_edited=bool(row.edited_by_user))


async def get_term(
    db: AsyncSession, *, user_id: uuid.UUID, term_id: uuid.UUID, now: datetime
) -> TermDetail:
    term = await get_owned_term(db, user_id, term_id)
    card = await db.scalar(select(Card).where(Card.term_id == term.id))
    occurrences = await db.scalars(
        select(Occurrence)
        .where(Occurrence.term_id == term.id)
        .order_by(Occurrence.captured_at.desc(), Occurrence.id.desc())
    )
    enrichment = await db.scalar(select(TermEnrichment).where(TermEnrichment.term_id == term.id))
    # Frases da IA na ordem gerada; as próprias depois, por data de criação.
    sentences = await db.scalars(
        select(ExampleSentence)
        .where(ExampleSentence.term_id == term.id)
        .order_by(
            (ExampleSentence.origin == SentenceOrigin.USER_WRITTEN).asc(),
            ExampleSentence.position,
            ExampleSentence.created_at,
            ExampleSentence.id,
        )
    )
    return TermDetail(
        id=term.id,
        text=term.text,
        notes=term.notes,
        created_at=term.created_at,
        occurrences=[occurrence_view(o) for o in occurrences],
        status=term.status,
        enrichment=EnrichmentView(
            payload=enrichment.payload,
            edited_by_user=enrichment.edited_by_user,
            canonical_form=enrichment.payload["canonical_form"],
        )
        if enrichment is not None
        else None,
        sentences=[
            SentenceView(id=s.id, text=s.text, translation_pt=s.translation_pt, origin=s.origin)
            for s in sentences
        ],
        merge_proposal=await _merge_proposal(db, term),
        new_context_pending=term.new_context_pending,
        spelling_corrected_from=term.spelling_corrected_from,
        text_confirmed=term.text_confirmed,
        review=None
        if card is None
        else card_review_view(card, await get_review_settings(db, user_id), now),
    )
