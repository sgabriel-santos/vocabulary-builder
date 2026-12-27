"""Edição manual do enriquecimento (RF-007)."""

import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import TermEnrichment
from app.application.enrichment.errors import NoEnrichment
from app.application.terms.dto import TermDetail
from app.application.terms.get_term import get_term
from app.application.terms.ownership import get_owned_term
from app.domain.audio import AudioConfig
from app.domain.enrichment_schema import EnrichmentPatch, apply_enrichment_patch
from app.domain.languages import Language


async def edit_enrichment(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    term_id: uuid.UUID,
    patch: EnrichmentPatch,
    now: datetime,
    tz: ZoneInfo,
    audio_config: AudioConfig,
) -> TermDetail:
    """Permitida inclusive durante um reprocessamento: o resultado novo sobrescreve a edição."""
    # Trava o termo: serializa com a aplicação do resultado pelo worker.
    term = await get_owned_term(db, user_id, term_id, for_update=True)
    enrichment = await db.scalar(select(TermEnrichment).where(TermEnrichment.term_id == term.id))
    if enrichment is None:
        raise NoEnrichment
    enrichment.payload = apply_enrichment_patch(enrichment.payload, patch, Language(term.language))
    enrichment.edited_by_user = True
    term.enrichment_revision += 1
    if patch.term_type is not None:
        term.term_type = patch.term_type
    await db.commit()
    return await get_term(
        db, user_id=user_id, term_id=term_id, now=now, tz=tz, audio_config=audio_config
    )
