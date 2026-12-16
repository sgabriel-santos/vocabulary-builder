"""Geração do material dos exercícios: reserva, chamadas ao LLM, gravação (blueprint §6.7).

Como no enriquecimento, a chamada ao LLM roda sem transação aberta e sem trava de linha.
O resultado só é gravado se a linha ainda existir com o mesmo `processing_id` e o enriquecimento
do termo não tiver mudado desde a reserva (RN-011).
"""

import asyncio
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import structlog
from sqlalchemy import ColumnElement, and_, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

from app.adapters.db.models import (
    Card,
    ExampleSentence,
    GapSentence,
    Occurrence,
    ProviderCallLog,
    Term,
    TermDistractors,
    TermEnrichment,
    UserSettings,
)
from app.adapters.db.models.provider_call_log import ERROR_MESSAGE_MAX
from app.application.enrichment.budget import budget_status
from app.application.enrichment.process import MAX_TRANSIENT_ATTEMPTS, ProcessingConfig
from app.application.enrichment.settings import get_settings
from app.application.exercises.prompt import (
    DistractorsPrompt,
    GapPrompt,
    PreviousGap,
    PromptKind,
    build_distractors_prompt,
    build_gap_prompt,
    prompt_version,
    repair_instruction,
    target_sense_index,
)
from app.application.languages.profile import language_settings
from app.application.session import SessionFactory
from app.domain.enrichment import (
    DEFAULT_DAILY_COST_LIMIT,
    CefrLevel,
    ProcessingOutcome,
    ProviderOperation,
    SentenceOrigin,
    day_start_utc,
    estimate_cost,
)
from app.domain.exercise_schema import (
    ExerciseValidationError,
    distractors_json_schema,
    gap_sentence_json_schema,
    validate_distractors,
    validate_gap_sentence,
)
from app.domain.exercises import MaterialStatus
from app.domain.languages import Language, displayed_definition
from app.domain.review import AiSentenceSource, CardSkill, OccurrenceSource, SenseContent
from app.ports.clock import Clock
from app.ports.llm import (
    LLMConfigError,
    LLMError,
    LLMProvider,
    LLMResult,
    LLMTransientError,
    RepairTurn,
)

logger = structlog.get_logger(__name__)

_PENDING = MaterialStatus.PENDING.value
_GENERATING = MaterialStatus.GENERATING.value
_READY = MaterialStatus.READY.value
_FAILED = MaterialStatus.FAILED.value

_OPERATIONS = {
    PromptKind.DISTRACTORS: (ProviderOperation.DISTRACTORS, ProviderOperation.DISTRACTORS_REPAIR),
    PromptKind.GAP_SENTENCE: (
        ProviderOperation.GAP_SENTENCE,
        ProviderOperation.GAP_SENTENCE_REPAIR,
    ),
}


@dataclass(frozen=True)
class ClaimedMaterial:
    kind: PromptKind
    row_id: uuid.UUID
    user_id: uuid.UUID
    term_id: uuid.UUID
    language: Language
    processing_id: uuid.UUID
    revision: int
    prompt: DistractorsPrompt | GapPrompt


def _model(kind: PromptKind) -> type[TermDistractors] | type[GapSentence]:
    return TermDistractors if kind is PromptKind.DISTRACTORS else GapSentence


# --- Reserva (RN-012) ---


class MaterialPromptError(Exception):
    """Não foi possível montar o prompt; a linha já foi marcada como `failed`."""


def _within_budget(user_id: InstrumentedAttribute[uuid.UUID], now: datetime) -> ColumnElement[bool]:
    spent_today = (
        select(func.coalesce(func.sum(ProviderCallLog.estimated_cost_usd), 0))
        .where(
            ProviderCallLog.user_id == user_id,
            ProviderCallLog.created_at >= day_start_utc(now),
        )
        .scalar_subquery()
    )
    return spent_today < func.coalesce(UserSettings.daily_cost_limit_usd, DEFAULT_DAILY_COST_LIMIT)


async def claim_next_material(db: AsyncSession, now: datetime) -> ClaimedMaterial | None:
    """Reserva o pendente cujo cartão vence primeiro, entre distratores e frases de lacuna."""
    distractor = (
        await db.execute(
            select(TermDistractors, Card.due_at, TermEnrichment.payload, Term)
            .join(Term, Term.id == TermDistractors.term_id)
            .join(
                Card,
                and_(Card.term_id == TermDistractors.term_id, Card.skill == CardSkill.MEANING),
            )
            .join(TermEnrichment, TermEnrichment.term_id == Term.id)
            .outerjoin(UserSettings, UserSettings.user_id == TermDistractors.user_id)
            .where(
                TermDistractors.status == _PENDING,
                TermDistractors.enrichment_revision == Term.enrichment_revision,
                _within_budget(TermDistractors.user_id, now),
            )
            .order_by(Card.due_at, TermDistractors.id)
            .limit(1)
            .with_for_update(of=TermDistractors, skip_locked=True)
        )
    ).first()
    gap = (
        await db.execute(
            select(GapSentence, Card, TermEnrichment.payload, Term)
            .join(Card, Card.id == GapSentence.card_id)
            .join(Term, Term.id == Card.term_id)
            .join(TermEnrichment, TermEnrichment.term_id == Term.id)
            .outerjoin(UserSettings, UserSettings.user_id == GapSentence.user_id)
            .where(
                GapSentence.status == _PENDING,
                GapSentence.enrichment_revision == Term.enrichment_revision,
                _within_budget(GapSentence.user_id, now),
            )
            .order_by(Card.due_at, GapSentence.id)
            .limit(1)
            .with_for_update(of=GapSentence, skip_locked=True)
        )
    ).first()

    claimed: ClaimedMaterial | None = None
    row: TermDistractors | GapSentence | None = None
    try:
        if distractor is not None and (gap is None or distractor.due_at <= gap.Card.due_at):
            row = distractor.TermDistractors
            payload, term = distractor.payload, distractor.Term
            senses = await _senses(db, term, payload)
            prompt: DistractorsPrompt | GapPrompt = build_distractors_prompt(
                language=Language(term.language),
                term_text=term.text,
                term_type=term.term_type,
                senses=senses,
            )
            claimed = _reserve(PromptKind.DISTRACTORS, row, term, prompt)
        elif gap is not None:
            gap_row = row = gap.GapSentence
            prompt = await _gap_prompt(db, gap.Card, gap.Term, gap.payload)
            gap_row.sense_index = prompt.sense_index
            claimed = _reserve(PromptKind.GAP_SENTENCE, gap_row, gap.Term, prompt)
    except Exception as error:
        # Payload malformado não pode deixar a linha `pending` e travar a fila inteira.
        if row is None:
            raise
        row_id, model = row.id, type(row)
        logger.exception("material_prompt_failed", row_id=str(row_id))
        await db.rollback()
        await db.execute(
            update(model)
            .where(model.id == row_id)
            .values(status=_FAILED, processing_id=None, last_error_code="unexpected_error")
        )
        await db.commit()
        raise MaterialPromptError from error
    await db.commit()  # sem reserva, só encerra a transação
    return claimed


def _reserve(
    kind: PromptKind,
    row: TermDistractors | GapSentence,
    term: Term,
    prompt: DistractorsPrompt | GapPrompt,
) -> ClaimedMaterial:
    processing_id = uuid.uuid7()
    row.status = _GENERATING
    row.processing_id = processing_id
    row.attempts += 1
    return ClaimedMaterial(
        kind,
        row.id,
        row.user_id,
        term.id,
        Language(term.language),
        processing_id,
        term.enrichment_revision,
        prompt,
    )


async def _senses(db: AsyncSession, term: Term, payload: dict[str, Any]) -> list[SenseContent]:
    level = (await language_settings(db, term.user_id, Language(term.language))).cefr_level
    return _sense_contents(payload, level)


def _sense_contents(payload: dict[str, Any], level: CefrLevel) -> list[SenseContent]:
    return [
        SenseContent(s["part_of_speech"], displayed_definition(s, level), s["translation_pt"])
        for s in payload.get("senses") or []
    ]


async def _gap_prompt(
    db: AsyncSession, card: Card, term: Term, payload: dict[str, Any]
) -> GapPrompt:
    language = Language(term.language)
    level = (await language_settings(db, term.user_id, language)).cefr_level
    senses = _sense_contents(payload, level)
    occurrences = list(await db.scalars(select(Occurrence).where(Occurrence.term_id == term.id)))
    examples = list(
        await db.scalars(select(ExampleSentence).where(ExampleSentence.term_id == term.id))
    )
    ai_sentences = [
        AiSentenceSource(
            s.id, s.text, s.translation_pt, s.sense_index, s.position or 0, s.used_form
        )
        for s in examples
        if s.origin == SentenceOrigin.AI_GENERATED
    ]
    ai_forms = [payload.get("canonical_form") or "", *(payload.get("inflections") or []), term.text]
    sense_index = target_sense_index(
        card.front_cursor,
        [
            OccurrenceSource(
                o.id, o.context_sentence, o.captured_at, o.sense_index, o.original_text
            )
            for o in occurrences
        ],
        ai_sentences,
        ai_forms,
        len(senses),
    )
    avoid = [
        *(s.text for s in examples),
        *(o.context_sentence for o in occurrences if o.context_sentence),
    ]
    previous_rows = await db.scalars(
        select(GapSentence)
        .where(
            GapSentence.card_id == card.id,
            GapSentence.status == _READY,
            GapSentence.text.is_not(None),
        )
        .order_by(GapSentence.ready_at, GapSentence.id)
    )
    previous = [
        PreviousGap(r.text, [r.text[a:b] for a, b in r.parts or []])
        for r in previous_rows
        if r.text is not None
    ]
    interests = (await get_settings(db, term.user_id)).interests
    return build_gap_prompt(
        language=language,
        term_text=term.text,
        term_type=term.term_type,
        canonical_form=payload.get("canonical_form") or term.text,
        senses=senses,
        sense_index=sense_index,
        cefr_level=level.value,
        interests=interests,
        avoid_sentences=avoid,
        previous=previous,
    )


# --- Chamadas (RN-012, RN-013) ---


async def run_material(
    db: AsyncSession,
    claimed: ClaimedMaterial,
    llm: LLMProvider,
    clock: Clock,
    config: ProcessingConfig,
) -> ProcessingOutcome | None:
    """`None`: devolvido à fila (limite) ou resultado descartado."""
    prompt = claimed.prompt
    schema = (
        distractors_json_schema()
        if claimed.kind is PromptKind.DISTRACTORS
        else gap_sentence_json_schema()
    )
    history: list[RepairTurn] = []
    operation, repair_operation = _OPERATIONS[claimed.kind]
    transient_failures = 0

    while True:
        budget = await budget_status(db, claimed.user_id, clock.now())
        await db.commit()  # não segura transação durante a chamada
        if budget.reached:
            await _release_to_queue(db, claimed)
            return None

        try:
            response = await llm.generate_json(
                system=prompt.system, user=prompt.user, json_schema=schema, history=history
            )
        except LLMTransientError as error:
            await _log_call(db, claimed, llm, clock, config, operation, error)
            transient_failures += 1
            if transient_failures >= MAX_TRANSIENT_ATTEMPTS:
                return await _mark_failed(db, claimed, clock, error.code, error.message)
            await asyncio.sleep(config.retry_base_seconds * 2 ** (transient_failures - 1))
            continue
        except LLMConfigError as error:
            await _log_call(db, claimed, llm, clock, config, operation, error)
            return await _mark_failed(db, claimed, clock, error.code, error.message)

        await _log_call(db, claimed, llm, clock, config, operation, response)
        try:
            values = _validate(claimed, response.text)
        except ExerciseValidationError as error:
            if history:
                return await _mark_failed(db, claimed, clock, "invalid_response", error.message)
            history = [RepairTurn(response.text, repair_instruction(error.message))]
            operation = repair_operation
            continue
        return await _store(db, claimed, values, llm, clock)


def _validate(claimed: ClaimedMaterial, raw: str) -> dict[str, Any]:
    prompt = claimed.prompt
    if isinstance(prompt, DistractorsPrompt):
        options = validate_distractors(
            raw, term_text=prompt.term_text, translations=prompt.translations
        )
        return {"options": options}
    gap = validate_gap_sentence(
        raw,
        language=claimed.language,
        term_text=prompt.term_text,
        canonical_form=prompt.canonical_form,
        existing_sentences=prompt.existing_sentences,
    )
    return {
        "text": gap.text,
        "parts": [list(p) for p in gap.parts],
        "other_forms": list(gap.other_forms),
        "translation_pt": gap.translation_pt,
        "translation_highlight": list(gap.translation_highlight),
        "sense_index": prompt.sense_index,
    }


async def _log_call(
    db: AsyncSession,
    claimed: ClaimedMaterial,
    llm: LLMProvider,
    clock: Clock,
    config: ProcessingConfig,
    operation: ProviderOperation,
    outcome: LLMResult | LLMError,
) -> None:
    """Grava a chamada numa transação própria: o gasto conta seja qual for o desfecho."""
    error = outcome if isinstance(outcome, LLMError) else None
    await db.execute(
        insert(ProviderCallLog).values(
            id=uuid.uuid7(),
            user_id=claimed.user_id,
            # Subconsulta: o termo pode ter sido excluído durante a chamada (FK).
            term_id=select(Term.id).where(Term.id == claimed.term_id).scalar_subquery(),
            processing_id=claimed.processing_id,
            provider=llm.provider,
            model=llm.model,
            operation=operation,
            input_tokens=outcome.input_tokens,
            output_tokens=outcome.output_tokens,
            latency_ms=outcome.latency_ms,
            estimated_cost_usd=estimate_cost(
                outcome.input_tokens,
                outcome.output_tokens,
                config.input_usd_per_mtok,
                config.output_usd_per_mtok,
            ),
            success=error is None,
            error_code=error.code if error else None,
            error_message=error.message[:ERROR_MESSAGE_MAX] if error else None,
            created_at=clock.now(),
        )
    )
    await db.commit()


# --- Desfechos ---


def _mine(claimed: ClaimedMaterial) -> tuple[ColumnElement[bool], ColumnElement[bool]]:
    model = _model(claimed.kind)
    return model.id == claimed.row_id, model.processing_id == claimed.processing_id


async def _release_to_queue(db: AsyncSession, claimed: ClaimedMaterial) -> None:
    """Limite atingido no meio da geração: volta para `pending`."""
    model = _model(claimed.kind)
    await db.execute(
        update(model).where(*_mine(claimed)).values(status=_PENDING, processing_id=None)
    )
    await db.commit()
    logger.info(
        "material_paused_by_daily_limit", kind=claimed.kind.value, row_id=str(claimed.row_id)
    )


async def _mark_failed(
    db: AsyncSession, claimed: ClaimedMaterial, clock: Clock, code: str, message: str
) -> ProcessingOutcome:
    logger.warning(
        "material_failed",
        kind=claimed.kind.value,
        term_id=str(claimed.term_id),
        error_code=code,
        error_message=message,
    )
    model = _model(claimed.kind)
    await db.execute(
        update(model)
        .where(*_mine(claimed))
        .values(
            status=_FAILED,
            processing_id=None,
            last_error_code=code[:64],
            updated_at=clock.now(),
        )
    )
    await db.commit()
    return ProcessingOutcome.FAILED


async def _store(
    db: AsyncSession,
    claimed: ClaimedMaterial,
    values: dict[str, Any],
    llm: LLMProvider,
    clock: Clock,
) -> ProcessingOutcome | None:
    model = _model(claimed.kind)
    revision = await db.scalar(
        select(Term.enrichment_revision)
        .where(Term.id == claimed.term_id)
        .with_for_update(read=True)
    )
    if revision is None:
        await db.commit()
        logger.info("material_result_discarded", reason="term_deleted", row_id=str(claimed.row_id))
        return None
    if revision != claimed.revision:
        await db.execute(
            update(model).where(*_mine(claimed)).values(status=_PENDING, processing_id=None)
        )
        await db.commit()
        logger.info(
            "material_result_discarded", reason="stale_revision", row_id=str(claimed.row_id)
        )
        return None
    now = clock.now()
    result = await db.execute(
        update(model)
        .where(*_mine(claimed))
        .values(
            **values,
            status=_READY,
            ready_at=now,
            model=llm.model,
            prompt_version=prompt_version(claimed.kind, claimed.language),
            processing_id=None,
            last_error_code=None,
            updated_at=now,
        )
    )
    await db.commit()
    if result.rowcount == 0:  # type: ignore[attr-defined]
        logger.info("material_result_discarded", reason="row_gone", row_id=str(claimed.row_id))
        return None
    return ProcessingOutcome.READY


# --- Unidade de trabalho do worker ---


async def process_next_material(
    session_factory: SessionFactory, llm: LLMProvider, clock: Clock, config: ProcessingConfig
) -> bool:
    """Gera o próximo material pendente. `False` quando não há nenhum disponível."""
    async with session_factory() as db:
        try:
            claimed = await claim_next_material(db, clock.now())
        except MaterialPromptError:
            return True
        if claimed is None:
            return False
        try:
            await run_material(db, claimed, llm, clock, config)
            return True
        except Exception:
            logger.exception("material_unexpected_error", row_id=str(claimed.row_id))
            await db.rollback()
    # Sessão nova: a anterior pode ter ficado inutilizável pelo erro.
    async with session_factory() as db:
        await _mark_failed(db, claimed, clock, "unexpected_error", "unexpected error; see logs")
    return True


async def reset_interrupted_material(db: AsyncSession) -> int:
    """Linhas que ficaram `generating` numa queda voltam para `pending`."""
    total = 0
    for model in (TermDistractors, GapSentence):
        result = await db.execute(
            update(model)
            .where(model.status == _GENERATING)
            .values(status=_PENDING, processing_id=None)
            .returning(model.id)
        )
        total += len(result.all())
    await db.commit()
    return total
