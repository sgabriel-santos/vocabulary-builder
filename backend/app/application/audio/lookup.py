"""Estado do áudio de cada texto exibido, numa única consulta (blueprint §6.7)."""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import AudioClip
from app.domain.audio import AudioStatus, AudioUiStatus, normalize_audio_text, text_hash, ui_status


@dataclass(frozen=True)
class AudioRef:
    status: AudioUiStatus
    clip_id: uuid.UUID | None


async def audio_refs(
    db: AsyncSession, *, user_id: uuid.UUID, voice: str, texts: Iterable[str]
) -> dict[str, AudioRef]:
    """Chaveado pelo texto recebido; textos vazios ficam de fora."""
    hashes: dict[str, bytes] = {}
    for text in texts:
        normalized = normalize_audio_text(text)
        if normalized is not None:
            hashes[text] = text_hash(normalized)
    if not hashes:
        return {}
    rows = await db.execute(
        select(AudioClip.id, AudioClip.text_hash, AudioClip.status).where(
            AudioClip.user_id == user_id,
            AudioClip.voice == voice,
            AudioClip.text_hash.in_(set(hashes.values())),
        )
    )
    by_hash = {row.text_hash: row for row in rows}
    refs: dict[str, AudioRef] = {}
    for text, hash_ in hashes.items():
        row = by_hash.get(hash_)
        refs[text] = (
            AudioRef(ui_status(AudioStatus(row.status)), row.id)
            if row is not None
            else AudioRef(ui_status(None), None)
        )
    return refs
