import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Occurrence, Term
from app.application.enrichment.triggers import request_processing
from app.application.terms.dto import CaptureResult, TermRef
from app.domain.enrichment import TriggerReason
from app.domain.languages import Language
from app.domain.terms import (
    TermOrigin,
    TermStatus,
    TermValidationError,
    ValidatedCapture,
    append_notes,
)
from app.ports.clock import Clock


async def insert_term(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    language: Language,
    display_text: str,
    normalized_text: str,
    notes: str | None,
    now: datetime,
) -> uuid.UUID | None:
    """Insere o termo na fila; `None` se o usuário já o tem no idioma."""
    # ON CONFLICT DO NOTHING: uma captura simultânea do mesmo termo novo espera a outra
    # terminar e cai no ramo "já existe", em vez de falhar por duplicidade.
    inserted_id: uuid.UUID | None = await db.scalar(
        pg_insert(Term)
        .values(
            id=uuid.uuid7(),
            user_id=user_id,
            language=language,
            text=display_text,
            normalized_text=normalized_text,
            notes=notes,
            status=TermStatus.PENDING,
            origin=TermOrigin.MANUAL,
            created_at=now,
            updated_at=now,
            queued_at=now,
        )
        .on_conflict_do_nothing(index_elements=["user_id", "language", "normalized_text"])
        .returning(Term.id)
    )
    return inserted_id


async def capture_term(
    db: AsyncSession,
    clock: Clock,
    *,
    user_id: uuid.UUID,
    language: Language,
    capture: ValidatedCapture,
) -> CaptureResult:
    now = clock.now()
    inserted_id = await insert_term(
        db,
        user_id=user_id,
        language=language,
        display_text=capture.display_text,
        normalized_text=capture.normalized_text,
        notes=capture.notes,
        now=now,
    )
    if inserted_id is not None:
        term_ref, created = TermRef(inserted_id, capture.display_text), True
    else:
        term = await db.scalar(
            select(Term)
            .where(
                Term.user_id == user_id,
                Term.language == language,
                Term.normalized_text == capture.normalized_text,
            )
            .with_for_update()
        )
        if term is None:  # excluído entre o conflito e o SELECT
            raise RuntimeError("term vanished during capture")
        try:
            term.notes = append_notes(term.notes, capture.notes)
        except TermValidationError:
            await db.rollback()
            raise
        await request_processing(db, term, TriggerReason.NEW_OCCURRENCE, now)
        term_ref, created = TermRef(term.id, term.text), False

    occurrence = Occurrence(
        term_id=term_ref.id,
        original_text=capture.original_text,
        context_sentence=capture.context_sentence,
        source_url=capture.source_url,
        source_timestamp_seconds=capture.source_timestamp_seconds,
        captured_at=now,
    )
    db.add(occurrence)
    await db.flush()
    await db.commit()
    return CaptureResult(
        created=created, term=term_ref, occurrence_id=occurrence.id, language=language
    )
