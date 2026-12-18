"""Processamento de um termo da fila: reserva, chamadas ao LLM, aplicação do resultado.

A chamada ao LLM roda sem transação aberta e sem trava de linha: captura e edição nunca
esperam a IA. O resultado só é aplicado se o termo ainda existir com o mesmo
`processing_id` (blueprint, seções 5 e 6).
"""

import asyncio
import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

import structlog
from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import (
    ExampleSentence,
    Occurrence,
    ProviderCallLog,
    Term,
    TermEnrichment,
    UserSettings,
)
from app.adapters.db.models.provider_call_log import ERROR_MESSAGE_MAX
from app.application.enrichment.budget import budget_status
from app.application.enrichment.prompt import (
    EnrichmentPrompt,
    OccurrenceInput,
    build_prompt,
    prompt_version,
    repair_instruction,
)
from app.application.enrichment.settings import get_settings
from app.application.languages.profile import language_settings
from app.application.review.cards import ensure_card
from app.domain.enrichment import (
    DEFAULT_DAILY_COST_LIMIT,
    ApplyText,
    EnrichmentValidationError,
    KeepText,
    ProcessingOutcome,
    ProposeMerge,
    ProviderOperation,
    SentenceOrigin,
    day_start_utc,
    decide_text,
    estimate_cost,
)
from app.domain.enrichment_schema import (
    BaseEnrichment,
    enrichment_json_schema,
    to_payload,
    validate_result,
)
from app.domain.languages import Language
from app.domain.terms import TermStatus, normalize_term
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

MAX_TRANSIENT_ATTEMPTS = 3
_UNIQUE_NORMALIZED = "uq_terms_user_id_language_normalized_text"


@dataclass(frozen=True)
class ProcessingConfig:
    input_usd_per_mtok: Decimal
    output_usd_per_mtok: Decimal
    retry_base_seconds: float


@dataclass(frozen=True)
class ClaimedTerm:
    term_id: uuid.UUID
    user_id: uuid.UUID
    language: Language
    processing_id: uuid.UUID
    prompt: EnrichmentPrompt


# --- Reserva (RN-010, RN-013, RN-014) ---


async def claim_next(db: AsyncSession, now: datetime) -> ClaimedTerm | None:
    """Reserva o próximo termo da fila, pulando usuários com o limite do dia atingido."""
    spent_today = (
        select(func.coalesce(func.sum(ProviderCallLog.estimated_cost_usd), 0))
        .where(
            ProviderCallLog.user_id == Term.user_id,
            ProviderCallLog.created_at >= day_start_utc(now),
        )
        .correlate(Term)
        .scalar_subquery()
    )
    daily_limit = func.coalesce(UserSettings.daily_cost_limit_usd, DEFAULT_DAILY_COST_LIMIT)
    term = await db.scalar(
        select(Term)
        .outerjoin(UserSettings, UserSettings.user_id == Term.user_id)
        .where(Term.status == TermStatus.PENDING, spent_today < daily_limit)
        .order_by(Term.queued_at, Term.id)
        .limit(1)
        .with_for_update(of=Term, skip_locked=True)
    )
    if term is None:
        await db.commit()  # nada a gravar; só encerra a transação
        return None

    processing_id = uuid.uuid7()
    term.status = TermStatus.ENRICHING
    term.processing_id = processing_id
    occurrences = await db.scalars(select(Occurrence).where(Occurrence.term_id == term.id))
    settings = await get_settings(db, term.user_id)
    level = await language_settings(db, term.user_id, Language(term.language))
    prompt = build_prompt(
        language=Language(term.language),
        term_text=term.text,
        occurrences=[
            OccurrenceInput(o.id, o.original_text, o.context_sentence, o.captured_at)
            for o in occurrences
        ],
        cefr_level=level.cefr_level.value,
        interests=settings.interests,
    )
    claimed = ClaimedTerm(term.id, term.user_id, Language(term.language), processing_id, prompt)
    await db.commit()
    return claimed


# --- Chamadas (RN-008, RN-009, RN-014, RN-016, RF-020) ---


async def run_processing(
    db: AsyncSession,
    claimed: ClaimedTerm,
    llm: LLMProvider,
    clock: Clock,
    config: ProcessingConfig,
) -> ProcessingOutcome | None:
    """Processa o termo reservado. `None`: devolvido à fila (limite) ou descartado (excluído)."""
    prompt = claimed.prompt
    schema = enrichment_json_schema(claimed.language)
    history: list[RepairTurn] = []
    operation = ProviderOperation.ENRICH_TERM
    transient_failures = 0

    while True:
        budget = await budget_status(db, claimed.user_id, clock.now())
        await db.commit()  # não segura transação durante a chamada
        if budget.reached:
            await release_to_queue(db, claimed)
            return None

        try:
            response = await llm.generate_json(
                system=prompt.system, user=prompt.user, json_schema=schema, history=history
            )
        except LLMTransientError as error:
            await _log_call(db, claimed, llm, clock, config, operation, error)
            transient_failures += 1
            if transient_failures >= MAX_TRANSIENT_ATTEMPTS:
                return await mark_failed(db, claimed, clock, error.code, error.message)
            await asyncio.sleep(config.retry_base_seconds * 2 ** (transient_failures - 1))
            continue
        except LLMConfigError as error:
            await _log_call(db, claimed, llm, clock, config, operation, error)
            return await mark_failed(db, claimed, clock, error.code, error.message)

        await _log_call(db, claimed, llm, clock, config, operation, response)
        try:
            result = validate_result(response.text, prompt.request, claimed.language)
        except EnrichmentValidationError as error:
            if history:
                return await mark_failed(db, claimed, clock, "invalid_response", error.message)
            history = [RepairTurn(response.text, repair_instruction(error.message))]
            operation = ProviderOperation.ENRICH_TERM_REPAIR
            continue
        return await apply_result(db, claimed, result, llm, clock)


async def _log_call(
    db: AsyncSession,
    claimed: ClaimedTerm,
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


async def _lock_current(db: AsyncSession, claimed: ClaimedTerm) -> Term | None:
    """O termo, travado, se ainda existir e ainda for deste processamento."""
    return await db.scalar(
        select(Term)
        .where(Term.id == claimed.term_id, Term.processing_id == claimed.processing_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


async def _finish(
    db: AsyncSession, term: Term, claimed: ClaimedTerm, outcome: ProcessingOutcome, clock: Clock
) -> None:
    await db.execute(
        update(ProviderCallLog)
        .where(ProviderCallLog.processing_id == claimed.processing_id)
        .values(processing_outcome=outcome)
    )
    term.processing_id = None
    term.status = TermStatus(outcome.value)
    # Gatilho recebido durante o processamento: um único processamento extra (RN-010).
    if term.reprocess_requested:
        term.status = TermStatus.PENDING
        term.queued_at = clock.now()
        term.reprocess_requested = False


async def release_to_queue(db: AsyncSession, claimed: ClaimedTerm) -> None:
    """Limite atingido no meio do processamento: volta para a fila na mesma posição."""
    term = await _lock_current(db, claimed)
    if term is not None:
        term.status = TermStatus.PENDING
        term.processing_id = None
        term.reprocess_requested = False
    await db.commit()
    logger.info("enrichment_paused_by_daily_limit", term_id=str(claimed.term_id))


async def mark_failed(
    db: AsyncSession, claimed: ClaimedTerm, clock: Clock, code: str, message: str
) -> ProcessingOutcome | None:
    """Enriquecimento anterior preservado; o erro vai para o log (inclusive credencial inválida)."""
    logger.warning(
        "enrichment_failed", term_id=str(claimed.term_id), error_code=code, error_message=message
    )
    term = await _lock_current(db, claimed)
    if term is None:
        await db.commit()  # nada a gravar; só encerra a transação
        return None
    await _finish(db, term, claimed, ProcessingOutcome.FAILED, clock)
    await db.commit()
    return ProcessingOutcome.FAILED


async def apply_result(
    db: AsyncSession,
    claimed: ClaimedTerm,
    result: BaseEnrichment,
    llm: LLMProvider,
    clock: Clock,
) -> ProcessingOutcome | None:
    term = await _lock_current(db, claimed)
    if term is None:
        await db.commit()  # nada a gravar; só encerra a transação
        logger.info("enrichment_result_discarded", term_id=str(claimed.term_id))
        return None

    if result.recognized:
        await _apply_text(db, term, result)
        await _upsert_enrichment(db, term, result, llm)
        await _replace_ai_sentences(db, term, result, clock)
        await _assign_senses(db, term, result, claimed.prompt)
        await ensure_card(db, term, clock.now())
        outcome = ProcessingOutcome.READY
    else:
        await db.execute(delete(TermEnrichment).where(TermEnrichment.term_id == term.id))
        await _replace_ai_sentences(db, term, None, clock)
        await _assign_senses(db, term, None, claimed.prompt)
        term.merge_target_id = None
        outcome = ProcessingOutcome.UNRECOGNIZED

    term.enrichment_revision += 1
    term.new_context_pending = False
    await _finish(db, term, claimed, outcome, clock)
    await db.commit()
    return outcome


async def _find_colliding(db: AsyncSession, term: Term, normalized: str) -> uuid.UUID | None:
    collision: uuid.UUID | None = await db.scalar(
        select(Term.id).where(
            Term.user_id == term.user_id,
            Term.language == term.language,
            Term.normalized_text == normalized,
            Term.id != term.id,
        )
    )
    return collision


async def _apply_text(db: AsyncSession, term: Term, result: BaseEnrichment) -> None:
    """Lema, correção de grafia ou proposta de fusão (RN-005 a RN-007)."""
    canonical = result.canonical_form
    if canonical is None:  # a validação garante quando `recognized`
        raise ValueError("recognized result without canonical_form")
    normalized = normalize_term(canonical)
    colliding = None
    if normalized != term.normalized_text and not term.text_confirmed:
        colliding = await _find_colliding(db, term, normalized)

    decision = decide_text(
        current_text=term.text,
        current_normalized=term.normalized_text,
        text_confirmed=term.text_confirmed,
        canonical_form=canonical,
        is_spelling_correction=bool(result.is_spelling_correction),
        colliding_term_id=colliding,
    )
    match decision:
        case KeepText():
            term.merge_target_id = None
        case ProposeMerge(target_id=target_id):
            term.merge_target_id = target_id
        case ApplyText(display=display, normalized=new_normalized, corrected_from=corrected_from):
            try:
                async with db.begin_nested():
                    term.text, term.normalized_text = display, new_normalized
                    term.merge_target_id = None
                    if corrected_from is not None:
                        term.spelling_corrected_from = corrected_from
                    await db.flush()
            except IntegrityError as exc:
                # Outro termo ganhou o mesmo texto durante a chamada: vira proposta (RN-006).
                if _UNIQUE_NORMALIZED not in str(exc.orig):
                    raise
                await db.refresh(term)
                term.merge_target_id = await _find_colliding(db, term, new_normalized)


async def _upsert_enrichment(
    db: AsyncSession, term: Term, result: BaseEnrichment, llm: LLMProvider
) -> None:
    payload = to_payload(result)
    enrichment = await db.scalar(select(TermEnrichment).where(TermEnrichment.term_id == term.id))
    if enrichment is None:
        enrichment = TermEnrichment(term_id=term.id)
        db.add(enrichment)
    enrichment.payload = payload
    enrichment.provider = llm.provider
    enrichment.model = llm.model
    enrichment.prompt_version = prompt_version(Language(term.language))
    enrichment.edited_by_user = False
    term.term_type = result.term_type


async def _replace_ai_sentences(
    db: AsyncSession, term: Term, result: BaseEnrichment | None, clock: Clock
) -> None:
    """Troca todas as frases da IA, inclusive as excluídas; as próprias ficam (RN-012)."""
    await db.execute(
        delete(ExampleSentence).where(
            ExampleSentence.term_id == term.id,
            ExampleSentence.origin == SentenceOrigin.AI_GENERATED,
        )
    )
    if result is None or result.example_sentences is None:
        return
    now = clock.now()
    db.add_all(
        ExampleSentence(
            term_id=term.id,
            text=sentence.text,
            translation_pt=sentence.translation_pt,
            origin=SentenceOrigin.AI_GENERATED,
            position=position,
            sense_index=sentence.sense - 1,
            used_form=sentence.used_form,
            created_at=now,
        )
        for position, sentence in enumerate(result.example_sentences)
    )


async def _assign_senses(
    db: AsyncSession, term: Term, result: BaseEnrichment | None, prompt: EnrichmentPrompt
) -> None:
    """Sentido de cada ocorrência enviada (RN-003). Ocorrências não enviadas ficam sem sentido."""
    await db.execute(
        update(Occurrence).where(Occurrence.term_id == term.id).values(sense_index=None)
    )
    if result is None:
        return
    for entry in result.occurrence_senses or []:
        # Excluída durante a chamada: o UPDATE não encontra nada.
        await db.execute(
            update(Occurrence)
            .where(
                Occurrence.id == prompt.occurrence_ids[entry.occurrence],
                Occurrence.term_id == term.id,
            )
            .values(sense_index=entry.sense - 1)
        )
