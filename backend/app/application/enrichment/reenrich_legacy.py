"""Reprocessamento em lote dos termos enriquecidos com um prompt antigo.

Sem idioma: os termos em v1, de antes de as frases indicarem o sentido (RF-019 da E3).
Com idioma: os termos daquele idioma fora da versão atual do prompt (FRD da F-21, §12).
"""

import uuid
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Term, TermEnrichment
from app.application.enrichment.budget import avg_cost_per_term
from app.application.enrichment.prompt import prompt_version
from app.application.enrichment.triggers import request_processing
from app.domain.enrichment import TriggerReason
from app.domain.languages import Language
from app.domain.terms import TermStatus
from app.ports.clock import Clock

LEGACY_PROMPT_VERSION = "enrich_term.v1"


@dataclass(frozen=True)
class LegacyEstimate:
    count: int
    # `None`: algum usuário com termos a reprocessar ainda não tem custo médio.
    cost_usd: Decimal | None


def _legacy_terms(language: Language | None) -> Select[Term]:
    query = (
        select(Term)
        .join(TermEnrichment, TermEnrichment.term_id == Term.id)
        .where(Term.status == TermStatus.READY, TermEnrichment.edited_by_user.is_(False))
        .order_by(Term.created_at, Term.id)
    )
    if language is None:
        return query.where(TermEnrichment.prompt_version == LEGACY_PROMPT_VERSION)
    return query.where(
        Term.language == language.value,
        TermEnrichment.prompt_version.not_in(
            [prompt_version(language), prompt_version(language, with_intent=True)]
        ),
    )


async def find_legacy(
    db: AsyncSession, language: Language | None = None
) -> list[tuple[uuid.UUID, uuid.UUID]]:
    """`(term_id, user_id)` dos termos a reprocessar, do mais antigo ao mais recente."""
    rows = await db.execute(_legacy_terms(language).with_only_columns(Term.id, Term.user_id))
    return [(term_id, user_id) for term_id, user_id in rows]


async def estimate_legacy(
    db: AsyncSession, now: datetime, language: Language | None = None
) -> LegacyEstimate:
    per_user = Counter(user_id for _, user_id in await find_legacy(db, language))
    total = sum(per_user.values())
    cost = Decimal(0)
    for user_id, count in per_user.items():
        average = await avg_cost_per_term(db, user_id, now)
        if average is None:
            await db.commit()  # só leitura; encerra a transação
            return LegacyEstimate(total, None)
        cost += average * count
    await db.commit()
    return LegacyEstimate(total, cost)


async def enqueue_legacy(db: AsyncSession, clock: Clock, language: Language | None = None) -> int:
    """Põe os termos no fim da fila. Repetir não reenfileira: os já tratados saem do filtro."""
    now = clock.now()
    enqueued = 0
    for term_id, _ in await find_legacy(db, language):
        # Refaz o filtro com a trava: o worker pode ter mudado o termo entretanto.
        term = await db.scalar(
            _legacy_terms(language).where(Term.id == term_id).with_for_update(of=Term)
        )
        if term is None:
            continue
        await request_processing(db, term, TriggerReason.PROMPT_UPGRADE, now)
        enqueued += 1
    await db.commit()
    return enqueued
