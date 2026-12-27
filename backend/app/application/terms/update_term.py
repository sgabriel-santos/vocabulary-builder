import enum
import uuid
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Term
from app.application.enrichment.triggers import request_processing
from app.application.terms.dto import TermDetail, TermRef
from app.application.terms.errors import TermConflict
from app.application.terms.get_term import get_term
from app.application.terms.ownership import get_owned_term
from app.domain.audio import AudioConfig
from app.domain.enrichment import TriggerReason
from app.domain.terms import (
    NOTES_MAX,
    TermStatus,
    validate_optional_text,
    validate_term_text,
)
from app.ports.clock import Clock

_UNIQUE_NORMALIZED = "uq_terms_user_id_language_normalized_text"


class Unset(enum.Enum):
    """Campo ausente no PATCH (diferente de `None`, que limpa ou é inválido)."""

    UNSET = enum.auto()


UNSET = Unset.UNSET


async def _find_by_normalized(
    db: AsyncSession, user_id: uuid.UUID, language: str, normalized: str, exclude_id: uuid.UUID
) -> Term | None:
    return await db.scalar(
        select(Term).where(
            Term.user_id == user_id,
            Term.language == language,
            Term.normalized_text == normalized,
            Term.id != exclude_id,
        )
    )


async def _on_text_edited(db: AsyncSession, term: Term, clock: Clock) -> None:
    # RN-007: o texto escolhido pelo usuário fica confirmado; editar um termo não
    # reconhecido é a exceção (a IA ainda pode corrigir a nova grafia).
    term.text_confirmed = term.status != TermStatus.UNRECOGNIZED
    term.spelling_corrected_from = None
    term.merge_target_id = None
    term.enrichment_revision += 1
    await request_processing(db, term, TriggerReason.TEXT_EDITED, clock.now())


async def update_term(
    db: AsyncSession,
    clock: Clock,
    *,
    user_id: uuid.UUID,
    term_id: uuid.UUID,
    term_raw: str | Unset | None = UNSET,
    notes_raw: str | Unset | None = UNSET,
    tz: ZoneInfo,
    audio_config: AudioConfig,
) -> TermDetail:
    term = await get_owned_term(db, user_id, term_id, for_update=True)
    language = term.language  # lido antes: o rollback expira o objeto
    normalized: str | None = None
    if term_raw is not UNSET:
        _, display, normalized = validate_term_text(term_raw)
        text_changed = normalized != term.normalized_text
        if text_changed:
            other = await _find_by_normalized(db, user_id, term.language, normalized, term.id)
            if other is not None:
                raise TermConflict(TermRef(other.id, other.text))
        if text_changed:
            # Antes de trocar o texto: a consulta do gatilho faria autoflush e anteciparia a
            # violação de unicidade da corrida, tratada no commit abaixo.
            await _on_text_edited(db, term, clock)
        term.text, term.normalized_text = display, normalized
    if notes_raw is not UNSET:
        term.notes = validate_optional_text(notes_raw, "notes", NOTES_MAX)

    try:
        await db.commit()
    except IntegrityError as exc:
        # Corrida: outro termo com o mesmo normalizado foi criado depois da checagem acima.
        await db.rollback()
        if normalized is not None and _UNIQUE_NORMALIZED in str(exc.orig):
            other = await _find_by_normalized(db, user_id, language, normalized, term_id)
            if other is not None:
                raise TermConflict(TermRef(other.id, other.text)) from exc
        raise
    return await get_term(
        db, user_id=user_id, term_id=term_id, now=clock.now(), tz=tz, audio_config=audio_config
    )
