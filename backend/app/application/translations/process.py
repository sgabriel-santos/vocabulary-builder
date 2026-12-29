"""Tradução das frases de contexto no worker: reserva, chamada ao LLM e gravação.

A chamada roda sem transação aberta; o resultado só é gravado se a linha ainda tiver o mesmo
`processing_id` e a frase for a da reserva (RN-011). Os logs nunca levam o texto da frase.
"""

import asyncio
import traceback
import uuid
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any, cast

import structlog
from sqlalchemy import ColumnElement, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import (
    Occurrence,
    OccurrenceTranslation,
    Term,
    TermEnrichment,
    UserSettings,
)
from app.application.enrichment.budget import budget_status, within_budget
from app.application.enrichment.process import MAX_TRANSIENT_ATTEMPTS, ProcessingConfig
from app.application.languages.profile import language_settings
from app.application.llm_log import log_llm_call
from app.application.session import SessionFactory
from app.application.translations.prompt import (
    TranslationPrompt,
    build_translation_prompt,
    prompt_version,
    repair_instruction,
)
from app.application.translations.reconcile import eligible_sentence
from app.domain.enrichment import CefrLevel, ProviderOperation
from app.domain.exercises import MaterialStatus
from app.domain.languages import Language, displayed_definition
from app.domain.review import SenseContent
from app.domain.translations import (
    TranslationValidationError,
    context_translation_json_schema,
    validate_context_translation,
)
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

# Erro de configuração pausa só esta fila e não conta como falha da frase (RN-009).
TRANSLATION_CONFIG_PAUSE_SECONDS = 600

_PENDING = MaterialStatus.PENDING.value
_GENERATING = MaterialStatus.GENERATING.value
_READY = MaterialStatus.READY.value
_FAILED = MaterialStatus.FAILED.value


class TranslationOutcome(StrEnum):
    READY = "ready"
    FAILED = "failed"
    DISCARDED = "discarded"
    PAUSED = "paused"
    CONFIG_ERROR = "config_error"


@dataclass(frozen=True)
class ClaimedTranslation:
    row_id: uuid.UUID
    occurrence_id: uuid.UUID
    user_id: uuid.UUID
    term_id: uuid.UUID
    language: Language
    processing_id: uuid.UUID
    sentence: str
    system: str
    user: str


class TranslationPromptError(Exception):
    """Não foi possível montar o prompt; a linha já foi marcada como `failed`."""


# --- Reserva ---


async def claim_next_translation(db: AsyncSession, now: datetime) -> ClaimedTranslation | None:
    """Reserva a pendente da frase capturada mais recentemente."""
    found = (
        await db.execute(
            select(OccurrenceTranslation, Occurrence, Term, TermEnrichment.payload)
            .join(Occurrence, Occurrence.id == OccurrenceTranslation.occurrence_id)
            .join(Term, Term.id == Occurrence.term_id)
            .join(TermEnrichment, TermEnrichment.term_id == Term.id)
            .outerjoin(UserSettings, UserSettings.user_id == Term.user_id)
            .where(
                OccurrenceTranslation.status == _PENDING,
                eligible_sentence(),
                within_budget(Term.user_id, now),
            )
            .order_by(Occurrence.captured_at.desc(), OccurrenceTranslation.id)
            .limit(1)
            .with_for_update(of=OccurrenceTranslation, skip_locked=True)
        )
    ).first()
    if found is None:
        await db.commit()  # só encerra a transação
        return None

    row, occurrence, term, payload = found
    row_id = row.id
    try:
        sentence = cast(str, occurrence.context_sentence)  # garantido por `eligible_sentence`
        prompt = await _build_prompt(db, term, occurrence, sentence, payload)
    except Exception as error:
        # Payload malformado não pode deixar a linha `pending` e travar a fila inteira.
        _log_unexpected("translation_prompt_failed", row_id, error)
        await db.rollback()
        await db.execute(
            update(OccurrenceTranslation)
            .where(OccurrenceTranslation.id == row_id)
            .values(**_failed_values("unexpected_error", now))
        )
        await db.commit()
        raise TranslationPromptError from error

    processing_id = uuid.uuid7()
    row.status = _GENERATING
    row.processing_id = processing_id
    claimed = ClaimedTranslation(
        row_id=row_id,
        occurrence_id=occurrence.id,
        user_id=term.user_id,
        term_id=term.id,
        language=Language(term.language),
        processing_id=processing_id,
        sentence=sentence,
        system=prompt.system,
        user=prompt.user,
    )
    await db.commit()
    return claimed


async def _build_prompt(
    db: AsyncSession,
    term: Term,
    occurrence: Occurrence,
    sentence: str,
    payload: dict[str, Any],
) -> TranslationPrompt:
    language = Language(term.language)
    level = (await language_settings(db, term.user_id, language)).cefr_level
    return build_translation_prompt(
        language=language,
        term_text=occurrence.original_text,
        sense=_sense(payload, occurrence.sense_index, level),
        sentence=sentence,
    )


def _sense(payload: dict[str, Any], index: int | None, level: CefrLevel) -> SenseContent | None:
    senses = payload.get("senses") or []
    if index is None or not 0 <= index < len(senses):
        return None
    sense = senses[index]
    return SenseContent(
        sense["part_of_speech"], displayed_definition(sense, level), sense["translation_pt"]
    )


# --- Chamadas ---


async def run_translation(
    db: AsyncSession,
    claimed: ClaimedTranslation,
    llm: LLMProvider,
    clock: Clock,
    config: ProcessingConfig,
) -> TranslationOutcome:
    schema = context_translation_json_schema()
    history: list[RepairTurn] = []
    operation = ProviderOperation.TRANSLATE_CONTEXT
    transient_failures = 0

    while True:
        budget = await budget_status(db, claimed.user_id, clock.now())
        await db.commit()  # não segura transação durante a chamada
        if budget.block is not None:
            await _release_to_queue(db, claimed)
            logger.info(
                "translation_paused_by_ai_limit",
                row_id=str(claimed.row_id),
                block=budget.block.value,
            )
            return TranslationOutcome.PAUSED

        try:
            response = await llm.generate_json(
                system=claimed.system, user=claimed.user, json_schema=schema, history=history
            )
        except LLMTransientError as error:
            await _log_call(db, claimed, llm, clock, config, operation, error)
            transient_failures += 1
            if transient_failures >= MAX_TRANSIENT_ATTEMPTS:
                return await _mark_failed(db, claimed, clock, error.code)
            await asyncio.sleep(config.retry_base_seconds * 2 ** (transient_failures - 1))
            continue
        except LLMConfigError as error:
            await _log_call(db, claimed, llm, clock, config, operation, error)
            await _release_to_queue(db, claimed)
            logger.warning(
                "translation_config_error", row_id=str(claimed.row_id), error_code=error.code
            )
            return TranslationOutcome.CONFIG_ERROR

        await _log_call(db, claimed, llm, clock, config, operation, response)
        try:
            translation = validate_context_translation(response.text)
        except TranslationValidationError as error:
            if history:
                return await _mark_failed(db, claimed, clock, "invalid_response")
            history = [RepairTurn(response.text, repair_instruction(error.message))]
            operation = ProviderOperation.TRANSLATE_CONTEXT_REPAIR
            continue
        return await _store(db, claimed, translation, llm, clock)


async def _log_call(
    db: AsyncSession,
    claimed: ClaimedTranslation,
    llm: LLMProvider,
    clock: Clock,
    config: ProcessingConfig,
    operation: ProviderOperation,
    outcome: LLMResult | LLMError,
) -> None:
    await log_llm_call(
        db,
        user_id=claimed.user_id,
        term_id=claimed.term_id,
        processing_id=claimed.processing_id,
        llm=llm,
        clock=clock,
        input_usd_per_mtok=config.input_usd_per_mtok,
        output_usd_per_mtok=config.output_usd_per_mtok,
        operation=operation,
        outcome=outcome,
    )


# --- Desfechos ---


def _mine(claimed: ClaimedTranslation) -> tuple[ColumnElement[bool], ColumnElement[bool]]:
    return (
        OccurrenceTranslation.id == claimed.row_id,
        OccurrenceTranslation.processing_id == claimed.processing_id,
    )


def _failed_values(code: str, now: datetime) -> dict[str, Any]:
    # A linha só reabre em outro dia, então `failed_days` sobe no máximo 1 por dia.
    return {
        "status": _FAILED,
        "processing_id": None,
        "failed_days": OccurrenceTranslation.failed_days + 1,
        "last_error_code": code[:64],
        "updated_at": now,
    }


def _log_unexpected(event: str, row_id: uuid.UUID, error: Exception) -> None:
    # Sem a mensagem da exceção: a do SQLAlchemy traz os parâmetros, com o texto.
    logger.error(
        event,
        row_id=str(row_id),
        error_type=type(error).__name__,
        stack="".join(traceback.format_tb(error.__traceback__)),
    )


async def _release_to_queue(db: AsyncSession, claimed: ClaimedTranslation) -> None:
    await db.execute(
        update(OccurrenceTranslation)
        .where(*_mine(claimed))
        .values(status=_PENDING, processing_id=None)
    )
    await db.commit()


async def _mark_failed(
    db: AsyncSession, claimed: ClaimedTranslation, clock: Clock, code: str
) -> TranslationOutcome:
    logger.warning(
        "translation_failed",
        row_id=str(claimed.row_id),
        term_id=str(claimed.term_id),
        error_code=code,
    )
    await db.execute(
        update(OccurrenceTranslation)
        .where(*_mine(claimed))
        .values(**_failed_values(code, clock.now()))
    )
    await db.commit()
    return TranslationOutcome.FAILED


async def _store(
    db: AsyncSession,
    claimed: ClaimedTranslation,
    translation: str,
    llm: LLMProvider,
    clock: Clock,
) -> TranslationOutcome:
    # A trava impede que a frase mude entre a comparação e a gravação.
    sentence = await db.scalar(
        select(Occurrence.context_sentence)
        .where(Occurrence.id == claimed.occurrence_id)
        .with_for_update(read=True)
    )
    if sentence != claimed.sentence:
        await _release_to_queue(db, claimed)
        logger.info(
            "translation_result_discarded", reason="stale_sentence", row_id=str(claimed.row_id)
        )
        return TranslationOutcome.DISCARDED
    now = clock.now()
    result = await db.execute(
        update(OccurrenceTranslation)
        .where(*_mine(claimed))
        .values(
            translation_pt=translation,
            status=_READY,
            ready_at=now,
            model=llm.model,
            prompt_version=prompt_version(claimed.language),
            processing_id=None,
            last_error_code=None,
            updated_at=now,
        )
    )
    await db.commit()
    if result.rowcount == 0:  # type: ignore[attr-defined]
        logger.info("translation_result_discarded", reason="row_gone", row_id=str(claimed.row_id))
        return TranslationOutcome.DISCARDED
    return TranslationOutcome.READY


# --- Unidade de trabalho do worker ---


async def process_next_translation(
    session_factory: SessionFactory, llm: LLMProvider, clock: Clock, config: ProcessingConfig
) -> TranslationOutcome | None:
    """Traduz a próxima frase pendente. `None` quando não há nenhuma disponível."""
    async with session_factory() as db:
        try:
            claimed = await claim_next_translation(db, clock.now())
        except TranslationPromptError:
            return TranslationOutcome.FAILED
        if claimed is None:
            return None
        try:
            return await run_translation(db, claimed, llm, clock, config)
        except Exception as error:
            _log_unexpected("translation_unexpected_error", claimed.row_id, error)
            await db.rollback()
    # Sessão nova: a anterior pode ter ficado inutilizável pelo erro.
    async with session_factory() as db:
        return await _mark_failed(db, claimed, clock, "unexpected_error")


async def reset_interrupted_translations(db: AsyncSession) -> int:
    """Linhas que ficaram `generating` numa queda voltam para `pending`."""
    result = await db.execute(
        update(OccurrenceTranslation)
        .where(OccurrenceTranslation.status == _GENERATING)
        .values(status=_PENDING, processing_id=None)
        .returning(OccurrenceTranslation.id)
    )
    total = len(result.all())
    await db.commit()
    return total
