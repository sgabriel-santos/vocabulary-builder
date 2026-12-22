"""Contagem de termos por estado do idioma ativo (RF-014, RF-015, RN-007)."""

import uuid
from dataclasses import dataclass, fields

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Card, Term
from app.application.review.settings import get_global_review_settings
from app.application.terms.list_terms import (
    STATUS_FILTERS,
    MasteryFilter,
    StatusFilter,
    mastery_filter,
)
from app.domain.languages import Language
from app.domain.review import CardSkill, ReviewSettings


@dataclass(frozen=True)
class TermCounts:
    total: int
    new: int
    learning: int
    review: int
    mastered: int
    leech: int
    suspended: int
    processing: int
    failed: int
    unrecognized: int
    merge_pending: int


_BY_MASTERY: tuple[MasteryFilter, ...] = (
    "new",
    "learning",
    "review",
    "mastered",
    "leech",
    "suspended",
)
_BY_STATUS: tuple[StatusFilter, ...] = ("processing", "failed", "unrecognized", "merge_pending")


async def count_terms(db: AsyncSession, *, user_id: uuid.UUID, language: Language) -> TermCounts:
    settings = await get_global_review_settings(db, user_id)
    # Os mesmos predicados da lista: a contagem de um botão é o total do filtro dele.
    filters = _conditions(settings)
    query = (
        select(
            func.count().label("total"),
            *(func.count().filter(condition).label(name) for name, condition in filters.items()),
        )
        .select_from(Term)
        .outerjoin(Card, (Card.term_id == Term.id) & (Card.skill == CardSkill.MEANING))
        .where(Term.user_id == user_id, Term.language == language)
    )
    row = (await db.execute(query)).one()._mapping
    return TermCounts(**{field.name: row[field.name] for field in fields(TermCounts)})


def _conditions(settings: ReviewSettings) -> dict[str, ColumnElement[bool]]:
    conditions: dict[str, ColumnElement[bool] | None] = {
        **{name: mastery_filter(name, settings) for name in _BY_MASTERY},
        **{name: STATUS_FILTERS[name] for name in _BY_STATUS},
    }
    return {name: condition for name, condition in conditions.items() if condition is not None}
