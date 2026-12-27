"""Envio de uma tentativa: avaliação pela IA, gravação e áudio da versão sugerida (blueprint §6.3).

O trabalho roda numa tarefa própria, aguardada com `asyncio.shield`: se o usuário sair da tela
(requisição cancelada), a avaliação termina e é gravada mesmo assim (FRD §6.1). Nada fica
gravado se a avaliação falhar (RF-010, RN-007). Nenhum passo toca em cartões (RN-015).
"""

import asyncio
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

import structlog
from sqlalchemy import insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Card, PracticeAttempt, PracticeRound, PracticeRoundTerm, Term
from app.application.enrichment.budget import budget_status
from app.application.enrichment.errors import DailyLimitReached
from app.application.languages.profile import get_active_language, language_settings
from app.application.practice.config import PracticeConfig
from app.application.practice.draw import term_senses
from app.application.practice.dto import (
    AttemptView,
    RoundTermView,
    SubmitResult,
    evaluation_view,
)
from app.application.practice.errors import (
    PracticeRequestInvalid,
    PracticeRoundNotFound,
    PracticeTermsUnavailable,
)
from app.application.practice.evaluate import evaluate_sentence
from app.application.practice.prompt import PromptTerm, build_evaluation_prompt, prompt_version
from app.application.practice.suggestion_audio import ensure_suggestion_audio
from app.application.progress.record import record_activity
from app.application.session import SessionFactory
from app.domain.audio import AudioConfig
from app.domain.languages import Language
from app.domain.practice import TERM_COUNT_MAX, TERM_COUNT_MIN, validate_attempt_text
from app.domain.time_zones import local_date
from app.ports.audio_storage import AudioStorage
from app.ports.clock import Clock
from app.ports.llm import LLMProvider
from app.ports.tts import TTSProvider

logger = structlog.get_logger(__name__)

# Referências fortes: sem elas o laço de eventos pode coletar uma tarefa cujo chamador saiu.
_INFLIGHT: set[asyncio.Task[SubmitResult]] = set()


@dataclass(frozen=True)
class SubmitCommand:
    """Exatamente um entre `round_id` (reenvio) e `term_ids` (1º envio, na ordem exibida)."""

    round_id: uuid.UUID | None
    term_ids: Sequence[uuid.UUID] | None
    text: str


@dataclass(frozen=True)
class SubmitDeps:
    session_factory: SessionFactory
    llm: LLMProvider
    tts: TTSProvider
    storage: AudioStorage
    clock: Clock
    config: PracticeConfig
    audio_config: AudioConfig


async def submit_attempt(
    deps: SubmitDeps, *, user_id: uuid.UUID, tz: ZoneInfo, cmd: SubmitCommand
) -> SubmitResult:
    task = asyncio.create_task(_submit(deps, user_id, tz, cmd))
    _INFLIGHT.add(task)
    task.add_done_callback(_forget)
    return await asyncio.shield(task)


def _forget(task: asyncio.Task[SubmitResult]) -> None:
    _INFLIGHT.discard(task)
    # Marca a exceção como lida: se o chamador saiu, ninguém mais a aguarda.
    if not task.cancelled():
        task.exception()


async def _submit(
    deps: SubmitDeps, user_id: uuid.UUID, tz: ZoneInfo, cmd: SubmitCommand
) -> SubmitResult:
    _check_request(cmd)
    text = validate_attempt_text(cmd.text)

    async with deps.session_factory() as db:
        if cmd.round_id is not None:
            terms = await _round_terms(db, user_id, cmd.round_id)
        elif cmd.term_ids is not None:
            terms = await _drawn_terms(db, user_id, cmd.term_ids)
        else:  # inalcançável: `_check_request` já recusou
            raise PracticeRequestInvalid
        budget = await budget_status(db, user_id, deps.clock.now())
        if budget.reached:
            raise DailyLimitReached(budget.spent, budget.limit)
        senses = await term_senses(db, [t.term_id for t in terms if t.term_id is not None])
        language = await _terms_language(db, user_id, cmd, terms)
        cefr = (await language_settings(db, user_id, language)).cefr_level.value
        # Nenhuma transação fica aberta durante a chamada à IA.
        await db.commit()

    prompt = build_evaluation_prompt(
        language,
        [
            PromptTerm(t.position, t.text, senses.get(t.term_id, []) if t.term_id else [])
            for t in terms
        ],
        text,
        cefr,
    )
    outcome = await evaluate_sentence(
        deps.session_factory,
        deps.llm,
        deps.clock,
        deps.config,
        user_id=user_id,
        prompt=prompt,
        term_count=len(terms),
    )
    evaluation = outcome.evaluation
    now = deps.clock.now()
    attempt_id = uuid.uuid7()
    suggested_text = evaluation.suggested_text.strip()

    async with deps.session_factory() as db:
        round_id = cmd.round_id or await _create_round(db, user_id, terms, language, now)
        try:
            await db.execute(
                insert(PracticeAttempt).values(
                    id=attempt_id,
                    round_id=round_id,
                    text=text,
                    evaluation=evaluation.model_dump(mode="json"),
                    naturalness=evaluation.naturalness.value,
                    suggested_text=suggested_text,
                    prompt_version=prompt_version(language),
                    created_at=now,
                )
            )
        except IntegrityError:
            if cmd.round_id is None:
                raise
            # A rodada foi excluída enquanto a IA avaliava: nada é gravado.
            await db.rollback()
            raise PracticeRoundNotFound from None
        await record_activity(db, user_id, local_date(now, tz))
        await db.commit()

    logger.info(
        "practice_evaluated",
        round_id=str(round_id),
        attempt_id=str(attempt_id),
        calls=outcome.calls,
        cost_usd=f"{outcome.cost_usd:f}",
        latency_ms=outcome.latency_ms,
    )
    audio = await ensure_suggestion_audio(
        deps.session_factory,
        deps.tts,
        deps.storage,
        deps.clock,
        deps.audio_config,
        user_id=user_id,
        language=language,
        text=suggested_text,
    )
    return SubmitResult(
        round_id=round_id,
        attempt=AttemptView(
            id=attempt_id,
            created_at=now,
            text=text,
            evaluation=evaluation_view(evaluation.model_dump(mode="json"), terms),
            suggested_audio=audio,
            recording=None,
        ),
    )


def _check_request(cmd: SubmitCommand) -> None:
    if (cmd.round_id is None) == (cmd.term_ids is None):
        raise PracticeRequestInvalid
    if cmd.term_ids is not None:
        ids = list(cmd.term_ids)
        if not TERM_COUNT_MIN <= len(ids) <= TERM_COUNT_MAX or len(set(ids)) != len(ids):
            raise PracticeRequestInvalid


async def _round_terms(
    db: AsyncSession, user_id: uuid.UUID, round_id: uuid.UUID
) -> list[RoundTermView]:
    """Termos guardados na rodada: o texto do sorteio vale mesmo se o termo mudou (RN-014)."""
    owned = await db.scalar(
        select(PracticeRound.id).where(
            PracticeRound.id == round_id, PracticeRound.user_id == user_id
        )
    )
    if owned is None:
        raise PracticeRoundNotFound
    rows = await db.execute(
        select(PracticeRoundTerm.position, PracticeRoundTerm.term_id, PracticeRoundTerm.term_text)
        .where(PracticeRoundTerm.round_id == round_id)
        .order_by(PracticeRoundTerm.position)
    )
    return [RoundTermView(position, term_id, text) for position, term_id, text in rows]


async def _terms_language(
    db: AsyncSession, user_id: uuid.UUID, cmd: SubmitCommand, terms: Sequence[RoundTermView]
) -> Language:
    """Idioma da rodada existente ou, no 1º envio, o dos termos sorteados (todos iguais)."""
    if cmd.round_id is not None:
        code = await db.scalar(
            select(PracticeRound.language).where(PracticeRound.id == cmd.round_id)
        )
    else:
        term_ids = [t.term_id for t in terms if t.term_id is not None]
        code = await db.scalar(select(Term.language).where(Term.id.in_(term_ids)).limit(1))
    return Language(code) if code is not None else await get_active_language(db, user_id)


async def _drawn_terms(
    db: AsyncSession, user_id: uuid.UUID, term_ids: Sequence[uuid.UUID]
) -> list[RoundTermView]:
    """Confere a elegibilidade no momento do envio, com a mesma regra do sorteio (RN-001)."""
    eligible = set(
        await db.scalars(
            select(Card.term_id)
            .join(Term, Term.id == Card.term_id)
            .where(
                Term.user_id == user_id,
                Term.id.in_(term_ids),
                Card.suspended.is_(False),
                Card.reps > 0,
            )
        )
    )
    unavailable = [term_id for term_id in term_ids if term_id not in eligible]
    if unavailable:
        raise PracticeTermsUnavailable(unavailable)
    languages = set(await db.scalars(select(Term.language).where(Term.id.in_(term_ids))))
    if len(languages) > 1:
        raise PracticeRequestInvalid
    rows = await db.execute(select(Term.id, Term.text).where(Term.id.in_(term_ids)))
    texts = {term_id: text for term_id, text in rows}
    return [
        RoundTermView(position, term_id, texts[term_id])
        for position, term_id in enumerate(term_ids, start=1)
    ]


async def _create_round(
    db: AsyncSession,
    user_id: uuid.UUID,
    terms: Sequence[RoundTermView],
    language: Language,
    now: datetime,
) -> uuid.UUID:
    round_id = uuid.uuid7()
    await db.execute(
        insert(PracticeRound).values(
            id=round_id, user_id=user_id, language=language.value, created_at=now
        )
    )
    for term in terms:
        # Subconsulta: um termo excluído durante a avaliação fica nulo, com o texto (RN-014).
        current_id = (
            select(Term.id).where(Term.id == term.term_id, Term.user_id == user_id)
        ).scalar_subquery()
        await db.execute(
            insert(PracticeRoundTerm).values(
                round_id=round_id,
                position=term.position,
                term_id=current_id,
                term_text=term.text,
            )
        )
    return round_id
