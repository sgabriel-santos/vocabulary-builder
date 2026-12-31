"""Salva o termo escolhido na busca em português (blueprint F-24 §6.4)."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Occurrence, Term
from app.application.languages.errors import LanguageNotStudied
from app.application.languages.profile import get_active_language, studying_languages
from app.application.terms.capture import insert_term
from app.application.terms.dto import SavedTerm, TermRef
from app.domain.languages import Language
from app.domain.suggestions import validate_distinction, validate_source_text
from app.domain.terms import validate_term_text
from app.ports.clock import Clock


async def save_from_portuguese(
    db: AsyncSession,
    clock: Clock,
    *,
    user_id: uuid.UUID,
    language: Language,
    term: str,
    source_text: str,
    distinction: str | None,
) -> SavedTerm:
    """Um termo que o usuário já tem fica intocado: sem ocorrência nem reprocessamento (RN-006)."""
    if language not in await studying_languages(db, user_id):
        raise LanguageNotStudied(language.value)
    original, display, normalized = validate_term_text(term)
    source_text = validate_source_text(source_text)
    distinction = validate_distinction(distinction)
    now = clock.now()

    async def insert() -> uuid.UUID | None:
        return await insert_term(
            db,
            user_id=user_id,
            language=language,
            display_text=display,
            normalized_text=normalized,
            notes=None,
            now=now,
        )

    existing: TermRef | None = None
    term_id = await insert()
    if term_id is None:
        existing = await _find(db, user_id, language, normalized)
        if existing is None:  # excluído entre o conflito e a leitura
            term_id = await insert()
            if term_id is None:
                raise RuntimeError("term vanished while being saved")

    if term_id is not None:
        ref = TermRef(term_id, display)
        db.add(
            Occurrence(
                term_id=term_id,
                original_text=original,
                captured_at=now,
                source_text_pt=source_text,
                source_distinction_pt=distinction,
            )
        )
    elif existing is not None:
        ref = existing
    saved = SavedTerm(
        created=term_id is not None,
        term=ref,
        language=language,
        active_language=await get_active_language(db, user_id),
    )
    await db.commit()
    return saved


async def _find(
    db: AsyncSession, user_id: uuid.UUID, language: Language, normalized: str
) -> TermRef | None:
    row = (
        await db.execute(
            select(Term.id, Term.text).where(
                Term.user_id == user_id,
                Term.language == language,
                Term.normalized_text == normalized,
            )
        )
    ).one_or_none()
    return None if row is None else TermRef(row.id, row.text)
