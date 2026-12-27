"""Cartões de revisão: criação, leitura e domínio (RF-001, RF-013, RF-016, RN-013, RN-018)."""

import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, case, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Card, Term
from app.application.review.dto import CardReviewView
from app.application.review.errors import CardNotFound
from app.domain.languages import Language
from app.domain.review import (
    CardSkill,
    CardState,
    Mastery,
    Phase,
    ReviewSettings,
    SchedulingState,
    mastery,
    strength,
)
from app.domain.time_zones import local_date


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


async def load_owned_card(
    db: AsyncSession, user_id: uuid.UUID, card_id: uuid.UUID, *, for_update: bool = False
) -> Card:
    """Cartão do usuário (RN-019); com `for_update`, trava só a linha do cartão (§5.4)."""
    query = (
        select(Card)
        .join(Term, Term.id == Card.term_id)
        .where(Card.id == card_id, Card.user_id == user_id)
    )
    if for_update:
        query = query.with_for_update(of=Card).execution_options(populate_existing=True)
    card = await db.scalar(query)
    if card is None:
        raise CardNotFound
    return card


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


def apply_state(card: Card, state: CardState) -> None:
    s = state.scheduling
    card.phase = s.phase.value
    card.step = s.step
    card.stability = s.stability
    card.difficulty = s.difficulty
    card.due_at = s.due_at
    card.last_review_at = s.last_review_at
    card.reps = state.reps
    card.lapses = state.lapses
    card.front_cursor = state.front_cursor


def schedule_seed(card: Card) -> str:
    """A mesma semente na prévia e na nota: o intervalo mostrado é o gravado (§6.6)."""
    return f"{card.id}:{card.reps}"


def card_mastery(card: Card, settings: ReviewSettings) -> Mastery:
    return mastery(
        reps=card.reps,
        phase=Phase(card.phase),
        stability=card.stability,
        lapses=card.lapses,
        mastered_days=settings.mastered_stability_days,
        leech_lapses=settings.leech_lapses,
    )


def card_strength(card: Card, settings: ReviewSettings) -> int:
    return strength(
        reps=card.reps, stability=card.stability, mastered_days=settings.mastered_stability_days
    )


def card_due_in_days(card: Card, now: datetime, tz: ZoneInfo) -> int | None:
    """Dias no fuso da conta até a próxima revisão: nulo se novo, negativo se atrasado."""
    return None if card.reps == 0 else (local_date(card.due_at, tz) - local_date(now, tz)).days


def card_review_view(
    card: Card, settings: ReviewSettings, now: datetime, tz: ZoneInfo
) -> CardReviewView:
    return CardReviewView(
        card_id=card.id,
        version=card.version,
        mastery=card_mastery(card, settings),
        strength=card_strength(card, settings),
        suspended=card.suspended,
        lapses=card.lapses,
        due_in_days=card_due_in_days(card, now, tz),
    )


def mastery_sql(settings: ReviewSettings) -> ColumnElement[str]:
    """`mastery()` em SQL, para filtrar a lista; os dois são comparados num teste."""
    return case(
        (Card.reps == 0, Mastery.NEW.value),
        (
            (Card.stability >= settings.mastered_stability_days)
            & (Card.phase != Phase.RELEARNING.value),
            Mastery.MASTERED.value,
        ),
        (Card.lapses >= settings.leech_lapses, Mastery.LEECH.value),
        (
            Card.phase.in_([Phase.LEARNING.value, Phase.RELEARNING.value]),
            Mastery.LEARNING.value,
        ),
        else_=Mastery.REVIEW.value,
    )


async def card_language(db: AsyncSession, card: Card) -> Language:
    return Language(
        await db.scalar(select(Term.language).where(Term.id == card.term_id).limit(1)) or ""
    )
