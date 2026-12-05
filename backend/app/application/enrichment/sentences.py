"""Frases de exemplo: próprias são criadas e editadas; qualquer uma pode ser excluída (RF-008)."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import ExampleSentence, TermEnrichment
from app.application.enrichment.errors import NoEnrichment, SentenceNotEditable, SentenceNotFound
from app.application.terms.dto import SentenceView
from app.application.terms.ownership import get_owned_term
from app.domain.enrichment import SentenceOrigin, validate_user_sentence
from app.ports.clock import Clock


def _view(sentence: ExampleSentence) -> SentenceView:
    return SentenceView(
        id=sentence.id,
        text=sentence.text,
        translation_pt=sentence.translation_pt,
        origin=sentence.origin,
    )


async def _owned_sentence(
    db: AsyncSession, user_id: uuid.UUID, term_id: uuid.UUID, sentence_id: uuid.UUID
) -> ExampleSentence:
    await get_owned_term(db, user_id, term_id)
    sentence = await db.scalar(
        select(ExampleSentence).where(
            ExampleSentence.id == sentence_id, ExampleSentence.term_id == term_id
        )
    )
    if sentence is None:
        raise SentenceNotFound
    return sentence


async def add_sentence(
    db: AsyncSession,
    clock: Clock,
    *,
    user_id: uuid.UUID,
    term_id: uuid.UUID,
    text: str,
    translation_pt: str | None,
) -> SentenceView:
    term = await get_owned_term(db, user_id, term_id)
    has_enrichment = await db.scalar(
        select(TermEnrichment.id).where(TermEnrichment.term_id == term.id)
    )
    if has_enrichment is None:
        raise NoEnrichment
    validated = validate_user_sentence(text, translation_pt)
    sentence = ExampleSentence(
        term_id=term.id,
        text=validated.text,
        translation_pt=validated.translation_pt,
        origin=SentenceOrigin.USER_WRITTEN,
        created_at=clock.now(),
    )
    db.add(sentence)
    await db.flush()
    view = _view(sentence)
    await db.commit()
    return view


async def update_sentence(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    term_id: uuid.UUID,
    sentence_id: uuid.UUID,
    text: str,
    translation_pt: str | None,
) -> SentenceView:
    sentence = await _owned_sentence(db, user_id, term_id, sentence_id)
    if sentence.origin != SentenceOrigin.USER_WRITTEN:
        raise SentenceNotEditable
    validated = validate_user_sentence(text, translation_pt)
    sentence.text, sentence.translation_pt = validated.text, validated.translation_pt
    await db.flush()
    view = _view(sentence)
    await db.commit()
    return view


async def delete_sentence(
    db: AsyncSession, *, user_id: uuid.UUID, term_id: uuid.UUID, sentence_id: uuid.UUID
) -> None:
    """O próximo processamento substitui todas as frases da IA, inclusive as excluídas (RN-012)."""
    sentence = await _owned_sentence(db, user_id, term_id, sentence_id)
    await db.delete(sentence)
    await db.commit()
