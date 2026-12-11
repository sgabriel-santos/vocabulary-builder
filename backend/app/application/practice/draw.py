"""Sorteio dos termos da prática (RF-003, RF-004, RF-006, RN-001 a RN-003). Não grava nada."""

import random
import uuid
from collections.abc import Collection
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Card, PracticeRound, PracticeRoundTerm, Term, TermEnrichment
from app.application.languages.profile import language_settings
from app.application.practice.dto import DrawnTermView, DrawView, SenseView
from app.application.review.settings import get_global_review_settings
from app.domain.enrichment import CefrLevel
from app.domain.languages import Language, displayed_definition
from app.domain.practice import RECENT_ROUNDS, DrawCandidate, draw_terms
from app.domain.review import Phase, mastery


async def eligible_candidates(
    db: AsyncSession, user_id: uuid.UUID, language: Language
) -> list[DrawCandidate]:
    """Termos com cartão não suspenso já revisado; `reps > 0` exclui `new` (RN-001)."""
    settings = await get_global_review_settings(db, user_id)
    rows = await db.execute(
        select(Card.term_id, Card.reps, Card.phase, Card.stability, Card.lapses)
        .join(Term, Term.id == Card.term_id)
        .where(
            Term.user_id == user_id,
            Term.language == language,
            Card.suspended.is_(False),
            Card.reps > 0,
        )
        .order_by(Card.term_id)
    )
    return [
        DrawCandidate(
            term_id,
            mastery(
                reps=reps,
                phase=Phase(phase),
                stability=stability,
                lapses=lapses,
                mastered_days=settings.mastered_stability_days,
                leech_lapses=settings.leech_lapses,
            ),
        )
        for term_id, reps, phase, stability, lapses in rows
    ]


async def recent_term_ids(
    db: AsyncSession, user_id: uuid.UUID, language: Language
) -> set[uuid.UUID]:
    """Termos das últimas rodadas salvas (RN-002); termos excluídos (nulos) ficam de fora."""
    latest = (
        select(PracticeRound.id)
        .where(PracticeRound.user_id == user_id, PracticeRound.language == language)
        .order_by(PracticeRound.created_at.desc(), PracticeRound.id.desc())
        .limit(RECENT_ROUNDS)
    )
    ids = await db.scalars(
        select(PracticeRoundTerm.term_id).where(
            PracticeRoundTerm.round_id.in_(latest.scalar_subquery()),
            PracticeRoundTerm.term_id.is_not(None),
        )
    )
    return {term_id for term_id in ids if term_id is not None}


def senses_from_payload(
    payload: dict[str, Any] | None, level: CefrLevel | None = None
) -> list[SenseView]:
    """Com `level`, a definição exibida (RN-007); sem ele, a do idioma estudado (prompt da IA)."""
    if payload is None:
        return []
    return [
        SenseView(
            s["part_of_speech"],
            s["definition"] if level is None else displayed_definition(s, level),
            s["translation_pt"],
        )
        for s in payload.get("senses") or []
    ]


async def term_senses(
    db: AsyncSession, term_ids: Collection[uuid.UUID], level: CefrLevel | None = None
) -> dict[uuid.UUID, list[SenseView]]:
    """Sentidos do enriquecimento vigente; termo sem enriquecimento não aparece no dicionário."""
    rows = await db.execute(
        select(TermEnrichment.term_id, TermEnrichment.payload).where(
            TermEnrichment.term_id.in_(term_ids)
        )
    )
    return {term_id: senses_from_payload(payload, level) for term_id, payload in rows}


async def draw(
    db: AsyncSession,
    user_id: uuid.UUID,
    language: Language,
    *,
    count: int,
    exclude_term_ids: Collection[uuid.UUID],
    rng: random.Random,
) -> DrawView:
    candidates = await eligible_candidates(db, user_id, language)
    picked = draw_terms(
        candidates, count, await recent_term_ids(db, user_id, language), set(exclude_term_ids), rng
    )
    ids = [c.term_id for c in picked]
    rows = await db.execute(select(Term.id, Term.text).where(Term.id.in_(ids)))
    texts = {term_id: text for term_id, text in rows}
    level = (await language_settings(db, user_id, language)).cefr_level
    senses = await term_senses(db, ids, level)
    return DrawView(
        terms=[DrawnTermView(i, texts[i], senses.get(i, [])) for i in ids],
        eligible_count=len(candidates),
    )
