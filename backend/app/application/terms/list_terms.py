import uuid
from datetime import datetime
from typing import Any, Literal

from sqlalchemy import ColumnElement, SQLColumnExpression, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Occurrence, Term, TermEnrichment
from app.application.enrichment.budget import budget_status
from app.application.terms.dto import TermListItem, TermPage
from app.domain.terms import TermStatus, unify_quotes

TermSort = Literal["recent", "last_seen", "alpha", "occurrences"]
StatusFilter = Literal["all", "ready", "processing", "failed", "unrecognized", "merge_pending"]

# A proposta de fusão vale em qualquer status: reprocessar ou falhar não a descarta.
_MERGE_PENDING = Term.merge_target_id.is_not(None)
_STATUS_FILTERS: dict[StatusFilter, ColumnElement[bool] | None] = {
    "all": None,
    "ready": Term.status == TermStatus.READY,
    "processing": Term.status.in_([TermStatus.PENDING, TermStatus.ENRICHING]),
    "failed": Term.status == TermStatus.FAILED,
    "unrecognized": Term.status == TermStatus.UNRECOGNIZED,
    "merge_pending": _MERGE_PENDING,
}

_ESCAPE = "\\"


def _escape_like(s: str) -> str:
    return s.replace(_ESCAPE, _ESCAPE * 2).replace("%", r"\%").replace("_", r"\_")


def _unified(col: SQLColumnExpression[Any]) -> ColumnElement[str]:
    # Mesma unificação de aspas tipográficas aplicada à busca (aspas curvas acham as retas).
    return func.translate(col, "\u2019\u2018\u201c\u201d", "''\"\"")


async def list_terms(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    q: str | None,
    sort: TermSort,
    limit: int,
    offset: int,
    status: StatusFilter = "all",
    now: datetime,
) -> TermPage:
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
    last_seen = func.coalesce(occ_stats.c.last, Term.created_at)
    base = (
        select(
            Term.id,
            Term.text,
            Term.created_at,
            Term.status,
            Term.term_type,
            _MERGE_PENDING.label("merge_pending"),
            TermEnrichment.payload["senses"][0]["translation_pt"].astext.label("main_translation"),
            count.label("cnt"),
            last_seen.label("last"),
        )
        .outerjoin(occ_stats, occ_stats.c.term_id == Term.id)
        .outerjoin(TermEnrichment, TermEnrichment.term_id == Term.id)
        .where(Term.user_id == user_id)
    )
    if (status_filter := _STATUS_FILTERS[status]) is not None:
        base = base.where(status_filter)

    if needle := (q or "").strip():
        pattern = f"%{_escape_like(unify_quotes(needle))}%"
        base = base.where(
            or_(
                _unified(Term.text).ilike(pattern, escape=_ESCAPE),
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
        )
        for row in rows
    ]
    failed_count = await db.scalar(
        select(func.count()).where(Term.user_id == user_id, Term.status == TermStatus.FAILED)
    )
    budget = await budget_status(db, user_id, now)
    return TermPage(
        items=items,
        total=total,
        failed_count=failed_count or 0,
        daily_limit_reached=budget.reached,
    )
