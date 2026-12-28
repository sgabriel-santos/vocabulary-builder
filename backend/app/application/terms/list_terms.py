import uuid
from datetime import datetime
from typing import Any, Literal
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, SQLColumnExpression, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Card, Occurrence, Term, TermEnrichment
from app.application.enrichment.budget import budget_status
from app.application.review.cards import card_due_in_days, card_mastery, card_strength, mastery_sql
from app.application.review.dto import CardBadgeView
from app.application.review.settings import get_global_review_settings
from app.application.terms.dto import TermListItem, TermPage
from app.domain.languages import Language
from app.domain.review import CardSkill, Mastery, ReviewSettings
from app.domain.terms import TermStatus, unify_quotes

TermSort = Literal["recent", "last_seen", "alpha", "occurrences"]
StatusFilter = Literal["all", "ready", "processing", "failed", "unrecognized", "merge_pending"]
MasteryFilter = Literal[
    "all", "new", "learning", "review", "mastered", "leech", "suspended", "no_card"
]

# A proposta de fusão vale em qualquer status: reprocessar ou falhar não a descarta.
_MERGE_PENDING = Term.merge_target_id.is_not(None)
STATUS_FILTERS: dict[StatusFilter, ColumnElement[bool] | None] = {
    "all": None,
    "ready": Term.status == TermStatus.READY,
    "processing": Term.status.in_([TermStatus.PENDING, TermStatus.ENRICHING]),
    "failed": Term.status == TermStatus.FAILED,
    "unrecognized": Term.status == TermStatus.UNRECOGNIZED,
    "merge_pending": _MERGE_PENDING,
}

_ESCAPE = "\\"


def mastery_filter(value: MasteryFilter, settings: ReviewSettings) -> ColumnElement[bool] | None:
    """RF-014: suspenso só aparece em "suspended"; os estados de domínio excluem suspensos."""
    if value == "all":
        return None
    if value == "no_card":
        return Card.id.is_(None)
    if value == "suspended":
        return Card.suspended.is_(True)
    return Card.suspended.is_(False) & (mastery_sql(settings) == Mastery(value).value)


def _escape_like(s: str) -> str:
    return s.replace(_ESCAPE, _ESCAPE * 2).replace("%", r"\%").replace("_", r"\_")


def _unified(col: SQLColumnExpression[Any]) -> ColumnElement[str]:
    # Mesma unificação de aspas tipográficas aplicada à busca (aspas curvas acham as retas).
    return func.translate(col, "\u2019\u2018\u201c\u201d", "''\"\"")


async def list_terms(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    language: Language,
    q: str | None,
    sort: TermSort,
    limit: int,
    offset: int,
    status: StatusFilter = "all",
    mastery: MasteryFilter = "all",
    now: datetime,
    tz: ZoneInfo,
) -> TermPage:
    settings = await get_global_review_settings(db, user_id)
    occ_stats = (
        select(
            Occurrence.term_id,
            func.count().label("cnt"),
            func.max(Occurrence.captured_at).label("last"),
        )
        .group_by(Occurrence.term_id)
        .subquery()
    )
    count = func.coalesce(occ_stats.c.cnt, 0)
    main_translation = TermEnrichment.payload["senses"][0]["translation_pt"].astext
    last_seen = func.coalesce(occ_stats.c.last, Term.created_at)
    base = (
        select(
            Term.id,
            Term.text,
            Term.created_at,
            Term.status,
            Term.term_type,
            _MERGE_PENDING.label("merge_pending"),
            main_translation.label("main_translation"),
            count.label("cnt"),
            last_seen.label("last"),
            Card,
        )
        .outerjoin(occ_stats, occ_stats.c.term_id == Term.id)
        .outerjoin(TermEnrichment, TermEnrichment.term_id == Term.id)
        .outerjoin(Card, (Card.term_id == Term.id) & (Card.skill == CardSkill.MEANING))
        .where(Term.user_id == user_id, Term.language == language)
    )
    if (status_filter := STATUS_FILTERS[status]) is not None:
        base = base.where(status_filter)
    if (by_mastery := mastery_filter(mastery, settings)) is not None:
        base = base.where(by_mastery)

    if needle := (q or "").strip():
        pattern = f"%{_escape_like(unify_quotes(needle))}%"
        base = base.where(
            or_(
                _unified(Term.text).ilike(pattern, escape=_ESCAPE),
                _unified(main_translation).ilike(pattern, escape=_ESCAPE),
                _unified(Term.notes).ilike(pattern, escape=_ESCAPE),
                # EXISTS (e não join): o termo aparece uma vez mesmo com várias ocorrências.
                exists().where(
                    Occurrence.term_id == Term.id,
                    _unified(Occurrence.context_sentence).ilike(pattern, escape=_ESCAPE),
                ),
            )
        )

    order = {
        "recent": [Term.created_at.desc()],
        "last_seen": [last_seen.desc()],
        "alpha": [func.lower(Term.text).asc()],
        "occurrences": [count.desc()],
    }[sort] + [Term.id.desc()]

    total = await db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = await db.execute(base.order_by(*order).limit(limit).offset(offset))
    items = [
        TermListItem(
            id=row.id,
            text=row.text,
            occurrence_count=row.cnt,
            created_at=row.created_at,
            last_seen_at=row.last,
            status=row.status,
            term_type=row.term_type,
            main_translation=row.main_translation,
            merge_pending=row.merge_pending,
            review=None if row.Card is None else _badge(row.Card, settings, now, tz),
        )
        for row in rows
    ]
    failed_count = await db.scalar(
        select(func.count()).where(
            Term.user_id == user_id,
            Term.language == language,
            Term.status == TermStatus.FAILED,
        )
    )
    budget = await budget_status(db, user_id, now)
    return TermPage(
        items=items,
        total=total,
        failed_count=failed_count or 0,
        daily_limit_reached=budget.block is not None,
        ai_block=budget.block,
    )


def _badge(card: Card, settings: ReviewSettings, now: datetime, tz: ZoneInfo) -> CardBadgeView:
    return CardBadgeView(
        mastery=card_mastery(card, settings),
        strength=card_strength(card, settings),
        suspended=card.suspended,
        due_in_days=card_due_in_days(card, now, tz),
    )
