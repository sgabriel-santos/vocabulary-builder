import dataclasses
import uuid
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import (
    Card,
    ExampleSentence,
    Occurrence,
    OccurrenceTranslation,
    Term,
    TermEnrichment,
)
from app.application.audio.lookup import AudioRef, audio_refs
from app.application.enrichment.budget import budget_status
from app.application.languages.profile import language_settings
from app.application.practice.history import term_practice_rounds
from app.application.review.cards import card_review_view
from app.application.review.settings import get_global_review_settings
from app.application.terms.dto import (
    EnrichmentView,
    MergeProposalView,
    OccurrenceView,
    SentenceView,
    TermDetail,
)
from app.application.terms.ownership import get_owned_term, occurrence_view
from app.domain.audio import AudioConfig, voice_for
from app.domain.enrichment import CefrLevel, SentenceOrigin
from app.domain.enrichment_schema import pronunciation
from app.domain.languages import Language, displayed_definition
from app.domain.terms import TermStatus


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


def _with_context_audio(view: OccurrenceView, refs: dict[str, AudioRef]) -> OccurrenceView:
    if view.context_sentence is None:
        return view
    return dataclasses.replace(view, context_audio=refs.get(view.context_sentence))


def _read_payload(payload: dict[str, Any], language: Language, level: CefrLevel) -> dict[str, Any]:
    """RN-007: a definição exibida é derivada na leitura, nada é gravado."""
    senses = [
        {**sense, "display_definition": displayed_definition(sense, level)}
        for sense in payload.get("senses") or []
    ]
    return {**payload, "senses": senses, "pronunciation": pronunciation(payload, language)}


async def get_term(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    term_id: uuid.UUID,
    now: datetime,
    tz: ZoneInfo,
    audio_config: AudioConfig,
) -> TermDetail:
    term = await get_owned_term(db, user_id, term_id)
    card = await db.scalar(select(Card).where(Card.term_id == term.id))
    occurrences = await db.execute(
        select(Occurrence, OccurrenceTranslation.translation_pt)
        .outerjoin(OccurrenceTranslation, OccurrenceTranslation.occurrence_id == Occurrence.id)
        .where(Occurrence.term_id == term.id)
        .order_by(Occurrence.captured_at.desc(), Occurrence.id.desc())
    )
    enrichment = await db.scalar(select(TermEnrichment).where(TermEnrichment.term_id == term.id))
    # Frases da IA na ordem gerada; as próprias depois, por data de criação.
    sentence_rows = await db.scalars(
        select(ExampleSentence)
        .where(ExampleSentence.term_id == term.id)
        .order_by(
            (ExampleSentence.origin == SentenceOrigin.USER_WRITTEN).asc(),
            ExampleSentence.position,
            ExampleSentence.created_at,
            ExampleSentence.id,
        )
    )
    occurrence_views = [occurrence_view(o, translation) for o, translation in occurrences]
    sentence_views = [
        SentenceView(id=s.id, text=s.text, translation_pt=s.translation_pt, origin=s.origin)
        for s in sentence_rows
    ]
    term_audio: AudioRef | None = None
    if enrichment is not None:
        refs = await audio_refs(
            db,
            user_id=user_id,
            voice=voice_for(audio_config, Language(term.language)),
            texts=[
                term.text,
                *(o.context_sentence for o in occurrence_views if o.context_sentence),
                *(s.text for s in sentence_views),
            ],
        )
        term_audio = refs.get(term.text)
        occurrence_views = [_with_context_audio(o, refs) for o in occurrence_views]
        sentence_views = [dataclasses.replace(s, audio=refs.get(s.text)) for s in sentence_views]
    ai_block = (
        (await budget_status(db, user_id, now)).block if term.status == TermStatus.PENDING else None
    )
    language = Language(term.language)
    level = (await language_settings(db, user_id, language)).cefr_level
    return TermDetail(
        id=term.id,
        language=language,
        text=term.text,
        notes=term.notes,
        created_at=term.created_at,
        occurrences=occurrence_views,
        status=term.status,
        ai_block=ai_block,
        enrichment=EnrichmentView(
            payload=_read_payload(enrichment.payload, language, level),
            edited_by_user=enrichment.edited_by_user,
            canonical_form=enrichment.payload["canonical_form"],
        )
        if enrichment is not None
        else None,
        sentences=sentence_views,
        merge_proposal=await _merge_proposal(db, term),
        new_context_pending=term.new_context_pending,
        spelling_corrected_from=term.spelling_corrected_from,
        text_confirmed=term.text_confirmed,
        review=None
        if card is None
        else card_review_view(card, await get_global_review_settings(db, user_id), now, tz),
        audio=term_audio,
        practice_rounds=await term_practice_rounds(db, user_id=user_id, term_id=term.id),
    )
