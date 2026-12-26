"""Reconciliação do material dos exercícios (blueprint §6.7; RN-009 a RN-011).

Idempotente: o que falta vira `pending`; o que não é mais desejado ou ficou com revisão antiga
é apagado. Linhas `generating` estão reservadas pelo worker e nunca são apagadas.
"""

import uuid
from datetime import datetime
from typing import Any, cast

import structlog
from sqlalchemy import ColumnElement, CursorResult, and_, delete, exists, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Card, GapSentence, Term, TermDistractors, TermEnrichment
from app.application.exercises.prompt import PromptKind, version_prefix
from app.domain.enrichment import day_start_utc
from app.domain.exercises import ExerciseConfig, MaterialStatus
from app.domain.review import CardSkill
from app.domain.terms import TermStatus

logger = structlog.get_logger(__name__)

_PENDING = MaterialStatus.PENDING.value
_GENERATING = MaterialStatus.GENERATING.value
_READY = MaterialStatus.READY.value
_FAILED = MaterialStatus.FAILED.value


def _eligible() -> ColumnElement[bool]:
    return and_(
        Card.suspended.is_(False),
        Term.status != TermStatus.UNRECOGNIZED.value,
        exists().where(TermEnrichment.term_id == Term.id),
    )


def _tier1(config: ExerciseConfig) -> ColumnElement[bool]:
    return or_(Card.reps == 0, Card.stability < config.tier2_days)


def _tier3(config: ExerciseConfig) -> ColumnElement[bool]:
    return and_(Card.reps > 0, Card.stability >= config.tier3_days)


def _count(result: Any) -> int:
    return int(cast(CursorResult[Any], result).rowcount)


async def reconcile_material(db: AsyncSession, config: ExerciseConfig, now: datetime) -> None:
    day_start = day_start_utc(now)
    counts = {
        **await _reconcile_distractors(db, config, now, day_start),
        **await _reconcile_gap_sentences(db, config, now, day_start),
    }
    await db.commit()
    if any(counts.values()):
        logger.info("material_reconciled", **counts)


async def _reconcile_distractors(
    db: AsyncSession, config: ExerciseConfig, now: datetime, day_start: datetime
) -> dict[str, int]:
    desired = (
        select(Term.id)
        .join(Card, Card.term_id == Term.id)
        .where(Card.skill == CardSkill.MEANING.value, _eligible(), _tier1(config))
    )
    desired_ids = desired.scalar_subquery()
    current_revision = (
        select(Term.enrichment_revision).where(Term.id == TermDistractors.term_id).scalar_subquery()
    )
    stale_not_generating = and_(
        TermDistractors.enrichment_revision != current_revision,
        TermDistractors.status != _GENERATING,
    )
    # Só refaz o que voltaria a ser mostrado; fora do degrau 1, espera o cartão descer.
    old_prompt = and_(
        TermDistractors.status == _READY,
        ~TermDistractors.prompt_version.startswith(
            version_prefix(PromptKind.DISTRACTORS), autoescape=True
        ),
    )

    deleted = await db.execute(
        delete(TermDistractors).where(
            TermDistractors.term_id.not_in(desired_ids),
            or_(TermDistractors.status == _PENDING, stale_not_generating),
        )
    )
    reopened_stale = await db.execute(
        update(TermDistractors)
        .where(TermDistractors.term_id.in_(desired_ids), or_(stale_not_generating, old_prompt))
        .values(
            enrichment_revision=current_revision,
            status=_PENDING,
            attempts=0,
            processing_id=None,
            queued_at=now,
            options=None,
            model=None,
            prompt_version=None,
            ready_at=None,
            last_error_code=None,
        )
    )
    reopened_failed = await db.execute(
        update(TermDistractors)
        .where(
            TermDistractors.term_id.in_(desired_ids),
            TermDistractors.status == _FAILED,
            TermDistractors.updated_at < day_start,
        )
        .values(status=_PENDING, attempts=0, queued_at=now)
    )
    missing = await db.execute(
        select(Term.user_id, Term.id, Term.enrichment_revision).where(
            Term.id.in_(desired),
            ~exists().where(TermDistractors.term_id == Term.id),
        )
    )
    rows = [
        {
            "id": uuid.uuid7(),
            "user_id": user_id,
            "term_id": term_id,
            "enrichment_revision": revision,
            "status": _PENDING,
            "queued_at": now,
        }
        for user_id, term_id, revision in missing
    ]
    if rows:
        await db.execute(insert(TermDistractors).on_conflict_do_nothing(), rows)
    return {
        "distractors_inserted": len(rows),
        "distractors_reopened": _count(reopened_stale) + _count(reopened_failed),
        "distractors_deleted": _count(deleted),
    }


async def _reconcile_gap_sentences(
    db: AsyncSession, config: ExerciseConfig, now: datetime, day_start: datetime
) -> dict[str, int]:
    wanted = (
        select(Card.id)
        .join(Term, Term.id == Card.term_id)
        .where(_eligible(), _tier3(config))
        .scalar_subquery()
    )
    current_revision = (
        select(Term.enrichment_revision)
        .join(Card, Card.term_id == Term.id)
        .where(Card.id == GapSentence.card_id)
        .scalar_subquery()
    )
    is_current = GapSentence.enrichment_revision == current_revision

    stale = await db.execute(
        delete(GapSentence).where(
            GapSentence.used_at.is_(None),
            ~is_current,
            GapSentence.status != _GENERATING,
        )
    )
    unwanted = await db.execute(
        delete(GapSentence).where(
            GapSentence.status == _PENDING, GapSentence.card_id.not_in(wanted)
        )
    )
    reopened = await db.execute(
        update(GapSentence)
        .where(
            GapSentence.card_id.in_(wanted),
            GapSentence.status == _FAILED,
            GapSentence.used_at.is_(None),
            is_current,
            GapSentence.updated_at < day_start,
        )
        .values(status=_PENDING, attempts=0, queued_at=now)
    )
    missing = await db.execute(
        select(Card.id, Card.user_id, Term.enrichment_revision)
        .join(Term, Term.id == Card.term_id)
        .where(
            Card.id.in_(wanted),
            ~exists().where(
                GapSentence.card_id == Card.id,
                GapSentence.used_at.is_(None),
                GapSentence.enrichment_revision == Term.enrichment_revision,
            ),
        )
    )
    rows = [
        {
            "id": uuid.uuid7(),
            "user_id": user_id,
            "card_id": card_id,
            "enrichment_revision": revision,
            "status": _PENDING,
            "queued_at": now,
        }
        for card_id, user_id, revision in missing
    ]
    if rows:
        await db.execute(insert(GapSentence), rows)
    return {
        "gaps_inserted": len(rows),
        "gaps_reopened": _count(reopened),
        "gaps_deleted": _count(stale) + _count(unwanted),
    }
