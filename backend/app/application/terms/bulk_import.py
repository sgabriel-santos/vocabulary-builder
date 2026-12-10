import uuid
from collections import Counter

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Occurrence, Term
from app.application.enrichment.triggers import request_processing
from app.application.terms.dto import BulkPreview, BulkSummary
from app.domain.enrichment import TriggerReason
from app.domain.languages import Language
from app.domain.terms import (
    LineStatus,
    TermErrorCode,
    TermOrigin,
    TermStatus,
    TermValidationError,
    ValidatedCapture,
    classify_batch,
    parse_bulk_text,
    validate_batch_source_url,
)
from app.ports.clock import Clock


async def _existing_normalized(
    db: AsyncSession, user_id: uuid.UUID, language: Language, candidates: set[str]
) -> set[str]:
    if not candidates:
        return set()
    rows = await db.scalars(
        select(Term.normalized_text).where(
            Term.user_id == user_id,
            Term.language == language,
            Term.normalized_text.in_(candidates),
        )
    )
    return set(rows)


async def preview_bulk_import(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    language: Language,
    text: str,
    source_url: str | None = None,
) -> BulkPreview:
    url = validate_batch_source_url(source_url)
    lines = parse_bulk_text(text)
    candidates = {line.capture.normalized_text for line in lines if line.capture}
    classified = classify_batch(
        lines, await _existing_normalized(db, user_id, language, candidates)
    )
    totals = Counter(c.status for c in classified)
    return BulkPreview(
        lines=classified,
        new=totals[LineStatus.NEW],
        existing=totals[LineStatus.EXISTING],
        invalid=totals[LineStatus.INVALID],
        source_url=url,
        language=language,
    )


async def confirm_bulk_import(
    db: AsyncSession,
    clock: Clock,
    *,
    user_id: uuid.UUID,
    language: Language,
    text: str,
    source_url: str | None = None,
) -> BulkSummary:
    url = validate_batch_source_url(source_url)
    lines = parse_bulk_text(text)
    valid: list[ValidatedCapture] = [line.capture for line in lines if line.capture]
    if not valid:
        raise TermValidationError(TermErrorCode.NO_VALID_LINES, "text")

    firsts: dict[str, str] = {}
    for capture in valid:
        firsts.setdefault(capture.normalized_text, capture.display_text)

    now = clock.now()
    try:
        # O estado do banco pode ter mudado desde a prévia: ON CONFLICT reaplica as regras
        # sobre o estado atual e o resumo conta só o que de fato foi inserido.
        created = await db.scalars(
            pg_insert(Term)
            .values(
                [
                    {
                        "id": uuid.uuid7(),
                        "user_id": user_id,
                        "language": language,
                        "text": display,
                        "normalized_text": normalized,
                        "status": TermStatus.PENDING,
                        "origin": TermOrigin.BULK_IMPORT,
                        "created_at": now,
                        "updated_at": now,
                        "queued_at": now,
                    }
                    for normalized, display in firsts.items()
                ]
            )
            .on_conflict_do_nothing(index_elements=["user_id", "language", "normalized_text"])
            .returning(Term.id)
        )
        created_ids = set(created.all())
        terms_created = len(created_ids)

        rows = await db.execute(
            select(Term.normalized_text, Term.id).where(
                Term.user_id == user_id,
                Term.language == language,
                Term.normalized_text.in_(firsts),
            )
        )
        id_by_normalized: dict[str, uuid.UUID] = {n: i for n, i in rows}

        # Um gatilho por termo existente, não por linha. Trava em ordem de id para que
        # lotes simultâneos não entrem em deadlock.
        existing_ids = set(id_by_normalized.values()) - created_ids
        if existing_ids:
            existing = await db.scalars(
                select(Term).where(Term.id.in_(existing_ids)).order_by(Term.id).with_for_update()
            )
            for term in existing:
                await request_processing(db, term, TriggerReason.NEW_OCCURRENCE, now)

        await db.execute(
            pg_insert(Occurrence).values(
                [
                    {
                        "id": uuid.uuid7(),
                        "term_id": id_by_normalized[c.normalized_text],
                        "original_text": c.original_text,
                        "context_sentence": c.context_sentence,
                        "source_url": url,
                        "captured_at": now,
                    }
                    for c in valid
                ]
            )
        )
        await db.commit()
    except Exception:
        await db.rollback()
        raise

    return BulkSummary(
        terms_created=terms_created,
        occurrences_added=len(valid) - terms_created,
        lines_ignored=len(lines) - len(valid),
        language=language,
    )
