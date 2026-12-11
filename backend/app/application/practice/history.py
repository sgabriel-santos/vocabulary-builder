"""Histórico de rodadas, detalhe, exclusão e rodadas de um termo (RF-014 a RF-017)."""

import uuid
from collections.abc import Sequence
from typing import Any

import structlog
from sqlalchemy import Row, delete, func, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import PracticeAttempt, PracticeRound, PracticeRoundTerm
from app.application.audio.lookup import AudioRef, audio_refs
from app.application.practice.dto import (
    AttemptView,
    LastAttemptView,
    RecordingView,
    RoundDetailView,
    RoundPage,
    RoundSummaryView,
    RoundTermView,
    TermPracticeView,
    evaluation_view,
)
from app.application.practice.errors import PracticeRoundNotFound
from app.domain.audio import AudioConfig, ui_status, voice_for
from app.domain.languages import Language
from app.domain.practice import Naturalness, TermVerdict, recording_key
from app.ports.audio_storage import AudioStorage

logger = structlog.get_logger(__name__)

TERM_ROUNDS_MAX = 20


async def list_rounds(
    db: AsyncSession, *, user_id: uuid.UUID, language: Language, limit: int, offset: int
) -> RoundPage:
    mine = (PracticeRound.user_id == user_id, PracticeRound.language == language)
    total = await db.scalar(select(func.count()).select_from(PracticeRound).where(*mine))
    rounds = list(
        await db.execute(
            select(PracticeRound.id, PracticeRound.created_at)
            .where(*mine)
            .order_by(PracticeRound.created_at.desc(), PracticeRound.id.desc())
            .limit(limit)
            .offset(offset)
        )
    )
    round_ids = [r.id for r in rounds]
    terms = await _round_terms(db, round_ids)
    last = await _last_attempts(db, round_ids)
    count_rows = await db.execute(
        select(PracticeAttempt.round_id, func.count())
        .where(PracticeAttempt.round_id.in_(round_ids))
        .group_by(PracticeAttempt.round_id)
    )
    counts: dict[uuid.UUID, int] = {round_id: n for round_id, n in count_rows}
    # A rodada e a 1ª tentativa nascem na mesma transação: toda rodada tem tentativa.
    return RoundPage(
        items=[
            RoundSummaryView(
                id=r.id,
                created_at=r.created_at,
                terms=terms.get(r.id, []),
                last_attempt=LastAttemptView(
                    text=last[r.id].text, naturalness=Naturalness(last[r.id].naturalness)
                ),
                attempt_count=counts[r.id],
            )
            for r in rounds
        ],
        total=total or 0,
    )


async def get_round(
    db: AsyncSession, *, user_id: uuid.UUID, audio_config: AudioConfig, round_id: uuid.UUID
) -> RoundDetailView:
    practice_round = await db.scalar(
        select(PracticeRound).where(PracticeRound.id == round_id, PracticeRound.user_id == user_id)
    )
    if practice_round is None:
        raise PracticeRoundNotFound
    terms = (await _round_terms(db, [round_id])).get(round_id, [])
    attempts = list(
        await db.scalars(
            select(PracticeAttempt)
            .where(PracticeAttempt.round_id == round_id)
            .order_by(PracticeAttempt.created_at, PracticeAttempt.id)
        )
    )
    refs = await audio_refs(
        db,
        user_id=user_id,
        voice=voice_for(audio_config, Language(practice_round.language)),
        texts=[a.suggested_text for a in attempts],
    )
    missing = AudioRef(ui_status(None), None)
    return RoundDetailView(
        id=practice_round.id,
        created_at=practice_round.created_at,
        terms=terms,
        attempts=[
            AttemptView(
                id=a.id,
                created_at=a.created_at,
                text=a.text,
                evaluation=evaluation_view(a.evaluation, terms),
                suggested_audio=refs.get(a.suggested_text, missing),
                recording=_recording_view(a),
            )
            for a in attempts
        ],
    )


async def delete_round(
    db: AsyncSession, storage: AudioStorage, *, user_id: uuid.UUID, round_id: uuid.UUID
) -> None:
    """Remove a rodada (termos e tentativas em CASCADE) e, depois do commit, as gravações.

    O áudio da versão sugerida sai pela reconciliação do worker, se o texto não for mais usado.
    """
    owned = await db.scalar(
        select(PracticeRound.id).where(
            PracticeRound.id == round_id, PracticeRound.user_id == user_id
        )
    )
    if owned is None:
        raise PracticeRoundNotFound
    # FOR UPDATE em todas as tentativas: um upload em curso termina antes e a chave da gravação
    # nova entra na lista. Filtrar `recording_id IS NOT NULL` no SQL pularia, sem esperar, a
    # tentativa cujo primeiro upload ainda não commitou (o filtro vê a versão anterior).
    recordings = await db.execute(
        select(PracticeAttempt.recording_id, PracticeAttempt.recording_mime_type)
        .where(PracticeAttempt.round_id == round_id)
        .with_for_update()
    )
    keys = [recording_key(user_id, rid, mime) for rid, mime in recordings if rid and mime]
    await db.execute(delete(PracticeRound).where(PracticeRound.id == round_id))
    await db.commit()
    logger.info("practice_round_deleted", round_id=str(round_id), recordings=len(keys))
    for key in keys:
        try:
            await storage.delete(key)
        except Exception:
            # Arquivo órfão é inofensivo: a rodada já não existe.
            logger.exception("practice_recording_delete_failed", round_id=str(round_id))


async def term_practice_rounds(
    db: AsyncSession, *, user_id: uuid.UUID, term_id: uuid.UUID
) -> list[TermPracticeView]:
    """Rodadas em que o termo foi sorteado, com o veredito dele na última tentativa (RF-016)."""
    rows = list(
        await db.execute(
            select(PracticeRound.id, PracticeRound.created_at, PracticeRoundTerm.position)
            .join(PracticeRoundTerm, PracticeRoundTerm.round_id == PracticeRound.id)
            .where(PracticeRound.user_id == user_id, PracticeRoundTerm.term_id == term_id)
            .order_by(PracticeRound.created_at.desc(), PracticeRound.id.desc())
            .limit(TERM_ROUNDS_MAX)
        )
    )
    last = await _last_attempts(db, [r.id for r in rows])
    views: list[TermPracticeView] = []
    for r in rows:
        attempt = last.get(r.id)
        verdict = _verdict(attempt.evaluation, r.position) if attempt else None
        if attempt is None or verdict is None:
            continue
        views.append(TermPracticeView(r.id, r.created_at, attempt.text, verdict))
    return views


async def _round_terms(
    db: AsyncSession, round_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, list[RoundTermView]]:
    if not round_ids:
        return {}
    rows = await db.execute(
        select(
            PracticeRoundTerm.round_id,
            PracticeRoundTerm.position,
            PracticeRoundTerm.term_id,
            PracticeRoundTerm.term_text,
        )
        .where(PracticeRoundTerm.round_id.in_(round_ids))
        .order_by(PracticeRoundTerm.round_id, PracticeRoundTerm.position)
    )
    terms: dict[uuid.UUID, list[RoundTermView]] = {}
    for round_id, position, term_id, text in rows:
        terms.setdefault(round_id, []).append(RoundTermView(position, term_id, text))
    return terms


async def _last_attempts(
    db: AsyncSession, round_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, Row[Any]]:
    if not round_ids:
        return {}
    rows = await db.execute(
        select(
            PracticeAttempt.round_id,
            PracticeAttempt.text,
            PracticeAttempt.naturalness,
            PracticeAttempt.evaluation,
        )
        .where(PracticeAttempt.round_id.in_(round_ids))
        .ext(distinct_on(PracticeAttempt.round_id))
        .order_by(
            PracticeAttempt.round_id, PracticeAttempt.created_at.desc(), PracticeAttempt.id.desc()
        )
    )
    return {row.round_id: row for row in rows}


def _verdict(evaluation: dict[str, Any], position: int) -> TermVerdict | None:
    for assessment in evaluation.get("terms", []):
        if assessment.get("term") == position:
            return TermVerdict(assessment["verdict"])
    return None


def _recording_view(attempt: PracticeAttempt) -> RecordingView | None:
    if (
        attempt.recording_id is None
        or attempt.recording_mime_type is None
        or attempt.recorded_at is None
    ):
        return None
    return RecordingView(attempt.recording_id, attempt.recording_mime_type, attempt.recorded_at)
