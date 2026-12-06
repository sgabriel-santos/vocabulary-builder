"""Cartões de revisão: criação e leitura (RF-001, RN-018)."""

import uuid
from datetime import datetime

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Card, Term
from app.domain.review import CardSkill, CardState, Phase, SchedulingState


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


def card_state(card: Card) -> CardState:
    return CardState(
        scheduling=SchedulingState(
            phase=Phase(card.phase),
            step=card.step,
            stability=card.stability,
            difficulty=card.difficulty,
            due_at=card.due_at,
            last_review_at=card.last_review_at,
        ),
        reps=card.reps,
        lapses=card.lapses,
        front_cursor=card.front_cursor,
    )


def schedule_seed(card: Card) -> str:
    """A mesma semente na prévia e na nota: o intervalo mostrado é o gravado (§6.6)."""
    return f"{card.id}:{card.reps}"
