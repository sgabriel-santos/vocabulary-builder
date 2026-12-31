"""Busca de um termo a partir de um texto em português (blueprint F-24 §6.2).

As chamadas à IA rodam numa tarefa própria, aguardada com `asyncio.shield`: se o usuário sair
da tela, o custo ainda é registrado. Nada é gravado em `terms` nem `occurrences`, e nem o
texto digitado nem a resposta da IA vão para os logs (RN-010). Por isso a tarefa devolve a
falha como valor: com o chamador cancelado, o `shield` imprime no logger `asyncio` o
traceback, com as exceções encadeadas, de uma tarefa que termina em exceção.
"""

import asyncio
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import structlog
from sqlalchemy import select

from app.adapters.db.models import Term
from app.application.enrichment.budget import ensure_budget
from app.application.languages.errors import LanguageNotStudied
from app.application.languages.profile import studying_languages
from app.application.llm_log import log_llm_call
from app.application.session import SessionFactory
from app.application.suggestions.config import SuggestionConfig
from app.application.suggestions.errors import SuggestionUnavailable
from app.application.suggestions.prompt import build_prompt, repair_instruction
from app.application.terms.dto import TermRef
from app.domain.enrichment import ProviderOperation
from app.domain.enrichment_schema import SpeechLevel
from app.domain.languages import Language
from app.domain.suggestions import (
    SuggestionOutcome,
    SuggestionResult,
    SuggestionValidationError,
    suggestion_json_schema,
    validate_source_text,
    validate_suggestions,
)
from app.domain.terms import normalize_term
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

MAX_CALLS = 2

# Referências fortes: sem elas o laço de eventos pode coletar uma tarefa cujo chamador saiu.
_INFLIGHT: set[asyncio.Task[SuggestionResult[Any] | _Failure]] = set()


@dataclass(frozen=True)
class _Failure:
    code: str


@dataclass(frozen=True)
class SuggestDeps:
    session_factory: SessionFactory
    llm: LLMProvider
    clock: Clock
    config: SuggestionConfig


@dataclass(frozen=True)
class SuggestionItem:
    expression: str
    explanation_pt: str | None
    distinction_pt: str | None
    romanization: str | None
    speech_level: SpeechLevel | None
    existing_term: TermRef | None


@dataclass(frozen=True)
class SearchResult:
    language: Language
    outcome: SuggestionOutcome
    suggestions: list[SuggestionItem]


async def suggest_terms(
    deps: SuggestDeps, *, user_id: uuid.UUID, language: Language, raw_text: str
) -> SearchResult:
    text = validate_source_text(raw_text)
    async with deps.session_factory() as db:
        if language not in await studying_languages(db, user_id):
            raise LanguageNotStudied(language.value)
        await ensure_budget(db, user_id, deps.clock.now())
        # Nenhuma transação fica aberta durante a chamada à IA.
        await db.commit()

    task = asyncio.create_task(_ask(deps, user_id, language, text))
    _INFLIGHT.add(task)
    task.add_done_callback(_forget)
    result = await asyncio.shield(task)
    if isinstance(result, _Failure):
        raise SuggestionUnavailable(result.code)

    normalized = [normalize_term(s.expression) for s in result.suggestions]
    existing = await _existing_terms(deps, user_id, language, normalized)
    return SearchResult(
        language=language,
        outcome=result.outcome,
        suggestions=[
            SuggestionItem(
                expression=s.expression,
                explanation_pt=s.explanation_pt,
                distinction_pt=s.distinction_pt,
                romanization=getattr(s, "romanization", None),
                speech_level=getattr(s, "speech_level", None),
                existing_term=existing.get(key),
            )
            for s, key in zip(result.suggestions, normalized, strict=True)
        ],
    )


def _forget(task: asyncio.Task[SuggestionResult[Any] | _Failure]) -> None:
    _INFLIGHT.discard(task)
    # Marca a exceção como lida: se o chamador saiu, ninguém mais a aguarda.
    if not task.cancelled():
        task.exception()


async def _ask(
    deps: SuggestDeps, user_id: uuid.UUID, language: Language, text: str
) -> SuggestionResult[Any] | _Failure:
    """No máximo duas chamadas, cada uma registrada seja qual for o desfecho (RN-008, RN-009)."""
    processing_id = uuid.uuid7()
    prompt = build_prompt(language, text)
    schema = suggestion_json_schema(language)
    history: list[RepairTurn] = []
    operation = ProviderOperation.SUGGEST_TERM
    calls = 0
    latency_ms = 0

    async def log(outcome: LLMResult | LLMError) -> None:
        nonlocal calls, latency_ms
        calls += 1
        latency_ms += outcome.latency_ms
        async with deps.session_factory() as db:
            await log_llm_call(
                db,
                user_id=user_id,
                term_id=None,
                processing_id=processing_id,
                llm=deps.llm,
                clock=deps.clock,
                input_usd_per_mtok=deps.config.input_usd_per_mtok,
                output_usd_per_mtok=deps.config.output_usd_per_mtok,
                operation=operation,
                outcome=outcome,
                # O provedor poderia repetir o texto digitado na mensagem (RN-010).
                keep_error_message=False,
            )

    def fail(code: str) -> _Failure:
        logger.warning(
            "term_suggestion_failed",
            user_id=str(user_id),
            language=language.value,
            error_code=code,
            latency_ms=latency_ms,
        )
        return _Failure(code)

    while True:
        response: LLMResult | LLMError
        try:
            response = await deps.llm.generate_json(
                system=prompt.system, user=prompt.user, json_schema=schema, history=history
            )
        except (LLMTransientError, LLMConfigError) as error:
            response = error

        await log(response)
        if isinstance(response, LLMError):
            if isinstance(response, LLMConfigError) or calls >= MAX_CALLS:
                return fail(response.code)
            await asyncio.sleep(deps.config.retry_delay_seconds)
            continue
        try:
            result = validate_suggestions(response.text, language)
        except SuggestionValidationError as error:
            if calls >= MAX_CALLS:
                return fail("invalid_response")
            history = [RepairTurn(response.text, repair_instruction(str(error)))]
            operation = ProviderOperation.SUGGEST_TERM_REPAIR
            continue
        logger.info(
            "term_suggested",
            user_id=str(user_id),
            language=language.value,
            outcome=result.outcome.value,
            suggestions=len(result.suggestions),
            latency_ms=latency_ms,
        )
        return result


async def _existing_terms(
    deps: SuggestDeps, user_id: uuid.UUID, language: Language, normalized: Sequence[str]
) -> dict[str, TermRef]:
    if not normalized:
        return {}
    async with deps.session_factory() as db:
        rows = await db.execute(
            select(Term.normalized_text, Term.id, Term.text).where(
                Term.user_id == user_id,
                Term.language == language,
                Term.normalized_text.in_(normalized),
            )
        )
        return {key: TermRef(term_id, term_text) for key, term_id, term_text in rows}
