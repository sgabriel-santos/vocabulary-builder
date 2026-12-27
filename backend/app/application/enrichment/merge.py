"""Fusão de termos proposta pela IA e recusa da proposta (RF-010, RF-011, RN-006)."""

import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import ExampleSentence, Occurrence, Term
from app.application.enrichment.errors import MergeStale, NoMergeProposal
from app.application.enrichment.triggers import request_processing
from app.application.terms.dto import TermDetail
from app.application.terms.errors import TermNotFound
from app.application.terms.get_term import get_term
from app.application.terms.ownership import get_owned_term
from app.domain.audio import AudioConfig
from app.domain.enrichment import SentenceOrigin, TriggerReason
from app.domain.terms import append_notes
from app.ports.clock import Clock


async def merge_terms(
    db: AsyncSession,
    clock: Clock,
    *,
    user_id: uuid.UUID,
    absorbed_id: uuid.UUID,
    target_id: uuid.UUID,
    target_text: str,
    tz: ZoneInfo,
    audio_config: AudioConfig,
) -> TermDetail:
    """O alvo sobrevive com texto, origem e data; o absorvido é excluído. Tudo ou nada."""
    # Trava os dois em ordem de id: duas fusões cruzadas não entram em deadlock.
    locked = await db.scalars(
        select(Term)
        .where(Term.user_id == user_id, Term.id.in_([absorbed_id, target_id]))
        .order_by(Term.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    terms = {term.id: term for term in locked}
    absorbed = terms.get(absorbed_id)
    if absorbed is None:
        raise TermNotFound
    if absorbed.merge_target_id is None:
        raise NoMergeProposal
    target = terms.get(target_id)
    # O cliente envia o que exibiu; qualquer diferença significa que a proposta mudou.
    if target is not None and target.language != absorbed.language:
        raise NoMergeProposal
    if absorbed.merge_target_id != target_id or target is None or target.text != target_text:
        raise MergeStale

    notes = append_notes(target.notes, absorbed.notes)  # notes_overflow: nada mudou ainda
    try:
        target.notes = notes
        await db.execute(
            update(Occurrence)
            .where(Occurrence.term_id == absorbed.id)
            .values(term_id=target.id, sense_index=None)
        )
        await db.execute(
            update(ExampleSentence)
            .where(
                ExampleSentence.term_id == absorbed.id,
                ExampleSentence.origin == SentenceOrigin.USER_WRITTEN,
            )
            .values(term_id=target.id)
        )
        await db.delete(absorbed)
        # Passa por cima das edições do alvo (exceção do RN-011).
        await request_processing(db, target, TriggerReason.MERGE, clock.now())
        await db.commit()
    except Exception:
        await db.rollback()
        raise
    return await get_term(
        db, user_id=user_id, term_id=target_id, now=clock.now(), tz=tz, audio_config=audio_config
    )


async def dismiss_merge(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    term_id: uuid.UUID,
    now: datetime,
    tz: ZoneInfo,
    audio_config: AudioConfig,
) -> TermDetail:
    """Manter separados: a IA não volta a propor nem a trocar o texto (RN-007)."""
    term = await get_owned_term(db, user_id, term_id, for_update=True)
    if term.merge_target_id is None:
        raise NoMergeProposal
    term.merge_target_id = None
    term.text_confirmed = True
    await db.commit()
    return await get_term(
        db, user_id=user_id, term_id=term_id, now=now, tz=tz, audio_config=audio_config
    )
