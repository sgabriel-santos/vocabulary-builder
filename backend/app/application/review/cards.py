"""Cartões de revisão: criação e leitura (RF-001, RN-018)."""

import uuid
from datetime import datetime

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Card, Term
from app.domain.review import CardSkill, Phase


async def ensure_card(db: AsyncSession, term: Term, now: datetime) -> None:
    """Cria o cartão novo do termo; se já existir, o progresso fica intacto."""
    await db.execute(
        pg_insert(Card)
        .values(
            id=uuid.uuid7(),
            user_id=term.user_id,
            term_id=term.id,
            skill=CardSkill.MEANING,
            phase=Phase.LEARNING,
            step=0,
            due_at=now,
            term_ready_at=now,
        )
        .on_conflict_do_nothing(index_elements=[Card.term_id, Card.skill])
    )
