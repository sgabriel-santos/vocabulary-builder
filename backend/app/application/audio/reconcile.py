"""Reconciliação da fila de áudio: textos desejados contra clips existentes (blueprint §6.1).

Idempotente e sem gatilhos nos casos de uso: cobre geração inicial, texto novo ou alterado,
backlog, limpeza, fusão, reprocessamento e troca de voz.
"""

import uuid
from datetime import datetime

import structlog
from sqlalchemy import Select, delete, func, or_, select, union
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.adapters.db.models import (
    AudioClip,
    Card,
    ExampleSentence,
    GapSentence,
    Occurrence,
    PracticeAttempt,
    PracticeRound,
    Term,
    TermEnrichment,
)
from app.domain.audio import (
    AudioConfig,
    AudioStatus,
    normalize_audio_text,
    storage_key,
    text_hash,
    voice_for,
)
from app.domain.exercises import MaterialStatus
from app.domain.languages import Language

logger = structlog.get_logger(__name__)

type ClipIdentity = tuple[uuid.UUID, str, bytes]


async def reconcile_audio(db: AsyncSession, config: AudioConfig, now: datetime) -> list[str]:
    """Enfileira os textos sem áudio, remove os clips sem uso e devolve os arquivos a apagar.

    Os arquivos só podem ser apagados depois do commit, pelo chamador.
    """
    desired = await _desired_texts(db, config)

    # Identidade calculada só em Python: `btrim` do Postgres e `str.strip` divergem em
    # tab, quebra de linha e NBSP, o que apagaria e recriaria o mesmo clip a cada ciclo.
    existing = await db.execute(
        select(AudioClip.id, AudioClip.user_id, AudioClip.voice, AudioClip.text_hash)
    )
    kept: set[ClipIdentity] = set()
    stale: list[uuid.UUID] = []
    for clip_id, user_id, clip_voice, clip_hash in existing:
        identity = (user_id, clip_voice, clip_hash)
        if identity in desired:
            kept.add(identity)
        else:
            stale.append(clip_id)

    missing = [
        {
            "id": uuid.uuid7(),
            "user_id": user_id,
            "voice": voice,
            "text": text,
            "text_hash": hash_,
            "status": AudioStatus.PENDING.value,
            "attempts": 0,
            "queued_at": now,
        }
        for (user_id, voice, hash_), text in desired.items()
        if (user_id, voice, hash_) not in kept
    ]
    if missing:
        await db.execute(insert(AudioClip).on_conflict_do_nothing(), missing)

    removed_files: list[str] = []
    if stale:
        removed = await db.execute(
            delete(AudioClip)
            .where(AudioClip.id.in_(stale))
            .returning(AudioClip.user_id, AudioClip.id, AudioClip.status)
        )
        removed_files = [
            storage_key(user_id, clip_id)
            for user_id, clip_id, status in removed
            if status == AudioStatus.READY
        ]

    await db.commit()
    if missing or stale:
        logger.info("audio_reconciled", inserted=len(missing), removed=len(stale))
    return removed_files


async def _desired_texts(db: AsyncSession, config: AudioConfig) -> dict[ClipIdentity, str]:
    """Textos com áudio (RN-001): termo, frases e contextos de termos com enriquecimento vigente,
    mais a versão sugerida de cada tentativa da prática (RN-011 da E5)."""
    enriched = (
        select(Term.id, Term.user_id, Term.language, Term.text)
        .join(TermEnrichment, TermEnrichment.term_id == Term.id)
        .cte("enriched")
    )
    rows = await db.execute(
        union(
            select(enriched.c.user_id, enriched.c.language, enriched.c.text),
            select(enriched.c.user_id, enriched.c.language, ExampleSentence.text).join(
                enriched, enriched.c.id == ExampleSentence.term_id
            ),
            select(enriched.c.user_id, enriched.c.language, Occurrence.context_sentence)
            .join(enriched, enriched.c.id == Occurrence.term_id)
            .where(Occurrence.context_sentence.is_not(None)),
            select(
                PracticeRound.user_id, PracticeRound.language, PracticeAttempt.suggested_text
            ).join(PracticeRound, PracticeRound.id == PracticeAttempt.round_id),
            _gap_sentence_texts(),
        )
    )
    desired: dict[ClipIdentity, str] = {}
    for user_id, language, raw in rows:
        voice = voice_for(config, Language(language))
        text = normalize_audio_text(raw)
        if voice is not None and text is not None:
            desired[(user_id, voice, text_hash(text))] = text
    return desired


def _gap_sentence_texts() -> Select[uuid.UUID, str, str]:
    """Frases de lacuna prontas ainda não usadas e a última usada de cada cartão (RF-016, D7)."""
    other = aliased(GapSentence)
    last_used = (
        select(other.id)
        .where(other.card_id == GapSentence.card_id, other.used_at.is_not(None))
        .order_by(other.used_at.desc(), other.id.desc())
        .limit(1)
        .scalar_subquery()
    )
    return (
        select(Term.user_id, Term.language, func.coalesce(GapSentence.text, ""))
        .select_from(GapSentence)
        .join(Card, Card.id == GapSentence.card_id)
        .join(Term, Term.id == Card.term_id)
        .where(
            GapSentence.status == MaterialStatus.READY.value,
            GapSentence.text.is_not(None),
            or_(GapSentence.used_at.is_(None), GapSentence.id == last_used),
        )
    )
