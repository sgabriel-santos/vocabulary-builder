"""Processamento de termos da fila com o `FakeLLMProvider` (RF-002, RN-003, RN-005 a RN-014)."""

import asyncio
import json
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
import pytest_asyncio
import structlog
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker
from structlog.testing import capture_logs

from app.adapters.db.models import (
    Card,
    ExampleSentence,
    Occurrence,
    ProviderCallLog,
    Term,
    TermEnrichment,
    User,
    UserSettings,
)
from app.application.enrichment import process
from app.application.enrichment.process import (
    ProcessingConfig,
    claim_next,
    run_processing,
)
from app.domain.enrichment import ProcessingOutcome, ProviderOperation, SentenceOrigin
from app.domain.languages import Language
from app.domain.review import Phase
from app.domain.terms import TermStatus
from app.ports.llm import LLMConfigError, LLMResult, LLMTransientError
from tests.factories import make_card, make_term, make_user_language
from tests.fakes.clock import FakeClock
from tests.fakes.llm import (
    FakeCall,
    FakeLLMProvider,
    enrichment_result,
    fake_result,
    korean_enrichment_response,
)

CONFIG = ProcessingConfig(Decimal("0.10"), Decimal("0.40"), retry_base_seconds=0)
QUEUED_AT = datetime(2025, 12, 1, 12, tzinfo=UTC)


async def _user(db: AsyncSession, email: str = "process@example.com") -> User:
    user = User(email=email, password_hash="x")
    db.add(user)
    await db.flush()
    return user


async def _pending(
    db: AsyncSession,
    user: User,
    text: str,
    *,
    queued_at: datetime = QUEUED_AT,
    status: TermStatus = TermStatus.PENDING,
    **kwargs: Any,
) -> Term:
    term = await make_term(db, user, text, **kwargs)
    term.status = status
    term.queued_at = queued_at
    await db.flush()
    return term


async def _reload(db: AsyncSession, term_id: uuid.UUID) -> Term | None:
    return await db.scalar(
        select(Term).where(Term.id == term_id).execution_options(populate_existing=True)
    )


async def _process(
    db: AsyncSession, llm: FakeLLMProvider, clock: FakeClock
) -> ProcessingOutcome | None:
    claimed = await claim_next(db, clock.now())
    assert claimed is not None
    return await run_processing(db, claimed, llm, clock, CONFIG)


async def _enrichment(db: AsyncSession, term_id: uuid.UUID) -> TermEnrichment | None:
    return await db.scalar(
        select(TermEnrichment)
        .where(TermEnrichment.term_id == term_id)
        .execution_options(populate_existing=True)
    )


async def _sentences(db: AsyncSession, term_id: uuid.UUID) -> list[ExampleSentence]:
    rows = await db.scalars(
        select(ExampleSentence)
        .where(ExampleSentence.term_id == term_id)
        .order_by(ExampleSentence.origin, ExampleSentence.position)
        .execution_options(populate_existing=True)
    )
    return list(rows)


async def _occurrences(db: AsyncSession, term_id: uuid.UUID) -> list[Occurrence]:
    rows = await db.scalars(
        select(Occurrence)
        .where(Occurrence.term_id == term_id)
        .order_by(Occurrence.captured_at)
        .execution_options(populate_existing=True)
    )
    return list(rows)


async def _logs(db: AsyncSession, user: User) -> list[ProviderCallLog]:
    rows = await db.scalars(
        select(ProviderCallLog)
        .where(ProviderCallLog.user_id == user.id)
        .order_by(ProviderCallLog.id)
        .execution_options(populate_existing=True)
    )
    return list(rows)


async def _add_enrichment(db: AsyncSession, term: Term, *, edited: bool = False) -> None:
    db.add(
        TermEnrichment(
            term_id=term.id,
            payload={"senses": []},
            provider="old",
            model="old-model",
            prompt_version="enrich_term.v0",
            edited_by_user=edited,
        )
    )
    db.add_all(
        [
            ExampleSentence(
                term_id=term.id, text="Old AI.", origin=SentenceOrigin.AI_GENERATED, position=0
            ),
            ExampleSentence(term_id=term.id, text="Mine.", origin=SentenceOrigin.USER_WRITTEN),
        ]
    )
    await db.flush()


async def _cards(db: AsyncSession, term_id: uuid.UUID) -> list[Card]:
    rows = await db.scalars(
        select(Card).where(Card.term_id == term_id).execution_options(populate_existing=True)
    )
    return list(rows)


def _transient(**tokens: Any) -> LLMTransientError:
    return LLMTransientError("503", "unavailable", **tokens)


# --- sucesso (RF-002, RF-020, RN-003, RN-012) ---


async def test_success_stores_enrichment_and_logs_the_call(
    db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    user = await _user(db_session)
    t0 = datetime(2025, 12, 1, tzinfo=UTC)
    term = await _pending(
        db_session, user, "give up", occurrences=[t0], context_sentence="I gave up."
    )
    db_session.add(
        Occurrence(term_id=term.id, original_text="give up", captured_at=t0 + timedelta(1))
    )
    await db_session.flush()
    llm = FakeLLMProvider([enrichment_result(occurrence_senses=[{"occurrence": 1, "sense": 2}])])

    outcome = await _process(db_session, llm, fake_clock)

    assert outcome == ProcessingOutcome.READY
    assert "I gave up." in llm.calls[0].user
    stored = await _reload(db_session, term.id)
    assert stored is not None
    assert (stored.status, stored.term_type, stored.processing_id) == (
        TermStatus.READY,
        "phrasal_verb",
        None,
    )
    enrichment = await _enrichment(db_session, term.id)
    assert enrichment is not None
    assert (enrichment.provider, enrichment.model, enrichment.prompt_version) == (
        "fake",
        "fake-model",
        "enrich_term.v5.en",
    )
    assert enrichment.payload["senses"][1]["translation_pt"] == "largar"
    assert "example_sentences" not in enrichment.payload
    sentences = await _sentences(db_session, term.id)
    assert [(s.origin, s.position, s.sense_index) for s in sentences] == [
        (SentenceOrigin.AI_GENERATED, 0, 0),
        (SentenceOrigin.AI_GENERATED, 1, 1),
        (SentenceOrigin.AI_GENERATED, 2, 0),
    ]
    assert [o.sense_index for o in await _occurrences(db_session, term.id)] == [1, None]
    [log] = await _logs(db_session, user)
    assert (log.operation, log.success, log.input_tokens, log.output_tokens) == (
        ProviderOperation.ENRICH_TERM,
        True,
        1000,
        1000,
    )
    assert log.estimated_cost_usd == Decimal("0.0005")
    assert (log.term_id, log.processing_outcome, log.created_at) == (
        term.id,
        ProcessingOutcome.READY,
        fake_clock.now(),
    )


# --- texto: lema, correção e colisão (RN-005 a RN-007) ---


async def test_lemma_replaces_text_and_keeps_original_occurrence(
    db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    user = await _user(db_session)
    term = await _pending(db_session, user, "gave up", occurrences=1)

    await _process(db_session, FakeLLMProvider([enrichment_result("give up")]), fake_clock)

    stored = await _reload(db_session, term.id)
    assert stored is not None
    assert (stored.text, stored.normalized_text, stored.spelling_corrected_from) == (
        "give up",
        "give up",
        None,
    )
    [occurrence] = await _occurrences(db_session, term.id)
    assert occurrence.original_text == "gave up"


async def test_spelling_correction_is_recorded(
    db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    user = await _user(db_session)
    term = await _pending(db_session, user, "recieve")
    llm = FakeLLMProvider(
        [
            enrichment_result(
                "receive", recognized=False, term_type="word", is_spelling_correction=None
            )
        ]
    )

    await _process(db_session, llm, fake_clock)

    stored = await _reload(db_session, term.id)
    assert stored is not None
    assert (stored.text, stored.spelling_corrected_from) == ("receive", "recieve")


async def test_collision_proposes_merge_and_keeps_text(
    db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    user = await _user(db_session)
    existing = await _pending(db_session, user, "give up", status=TermStatus.READY)
    term = await _pending(db_session, user, "gave up")

    await _process(db_session, FakeLLMProvider([enrichment_result("give up")]), fake_clock)

    stored = await _reload(db_session, term.id)
    assert stored is not None
    assert (stored.text, stored.merge_target_id, stored.status) == (
        "gave up",
        existing.id,
        TermStatus.READY,
    )


async def test_collision_ignores_term_of_other_language(
    db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    user = await _user(db_session)
    await make_term(db_session, user, "give up", language=Language.KO)
    term = await _pending(db_session, user, "gave up")

    await _process(db_session, FakeLLMProvider([enrichment_result("give up")]), fake_clock)

    stored = await _reload(db_session, term.id)
    assert stored is not None
    assert (stored.text, stored.merge_target_id) == ("give up", None)


async def test_collision_detected_only_on_flush_becomes_a_proposal(
    db_session: AsyncSession, fake_clock: FakeClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = await _user(db_session)
    existing = await _pending(db_session, user, "give up", status=TermStatus.READY)
    term = await _pending(db_session, user, "gave up")
    real = process._find_colliding
    answers: list[uuid.UUID | None] = []

    async def miss_first(db: AsyncSession, t: Term, normalized: str) -> uuid.UUID | None:
        # Simula o outro termo criado entre a busca e a gravação do lema.
        answer = await real(db, t, normalized) if answers else None
        answers.append(answer)
        return answer

    monkeypatch.setattr(process, "_find_colliding", miss_first)

    outcome = await _process(
        db_session, FakeLLMProvider([enrichment_result("give up")]), fake_clock
    )

    assert outcome == ProcessingOutcome.READY
    assert answers == [None, existing.id]
    stored = await _reload(db_session, term.id)
    assert stored is not None
    assert (stored.text, stored.normalized_text, stored.merge_target_id) == (
        "gave up",
        "gave up",
        existing.id,
    )


async def test_confirmed_text_is_kept_without_proposal(
    db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    user = await _user(db_session)
    await _pending(db_session, user, "give up", status=TermStatus.READY)
    term = await _pending(db_session, user, "gave up")
    term.text_confirmed = True
    await db_session.flush()

    await _process(db_session, FakeLLMProvider([enrichment_result("give up")]), fake_clock)

    stored = await _reload(db_session, term.id)
    assert stored is not None
    assert (stored.text, stored.merge_target_id) == ("gave up", None)


# --- reprocessamento (RN-011, RN-012) ---


async def test_reprocessing_replaces_ai_content_and_keeps_user_sentences(
    db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    user = await _user(db_session)
    old_target = await _pending(db_session, user, "give in", status=TermStatus.READY)
    term = await _pending(db_session, user, "give up")
    await _add_enrichment(db_session, term, edited=True)
    term.new_context_pending = True
    term.merge_target_id = old_target.id
    term.spelling_corrected_from = "giv up"
    await db_session.flush()

    await _process(db_session, FakeLLMProvider([enrichment_result("give up")]), fake_clock)

    stored = await _reload(db_session, term.id)
    assert stored is not None
    assert (stored.new_context_pending, stored.merge_target_id) == (False, None)
    assert stored.spelling_corrected_from == "giv up"
    enrichment = await _enrichment(db_session, term.id)
    assert enrichment is not None
    assert (enrichment.edited_by_user, enrichment.provider) == (False, "fake")
    sentences = await _sentences(db_session, term.id)
    assert [s.text for s in sentences if s.origin == SentenceOrigin.USER_WRITTEN] == ["Mine."]
    assert [s.text for s in sentences if s.origin == SentenceOrigin.AI_GENERATED] == [
        "Sentence 1 with give up.",
        "Sentence 2 with give up.",
        "Sentence 3 with give up.",
    ]


# --- cartão de revisão (E3: RF-001, RN-018) ---


async def test_first_ready_creates_a_new_card(
    db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    user = await _user(db_session)
    term = await _pending(db_session, user, "give up")

    await _process(db_session, FakeLLMProvider([enrichment_result()]), fake_clock)

    [card] = await _cards(db_session, term.id)
    assert (card.user_id, card.skill, card.phase, card.step) == (
        user.id,
        "meaning",
        Phase.LEARNING,
        0,
    )
    assert (card.reps, card.lapses, card.stability, card.suspended) == (0, 0, None, False)
    assert card.due_at == card.term_ready_at == fake_clock.now()


async def test_reprocessing_keeps_the_card_progress(
    db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    user = await _user(db_session)
    term = await _pending(db_session, user, "give up")
    await _add_enrichment(db_session, term)
    reviewed = await make_card(
        db_session,
        term,
        phase=Phase.REVIEW,
        step=None,
        stability=12.5,
        difficulty=5.0,
        due_at=QUEUED_AT + timedelta(days=12),
        last_review_at=QUEUED_AT,
        reps=4,
        lapses=1,
        front_cursor=3,
        version=5,
    )
    before = (reviewed.id, reviewed.term_ready_at, reviewed.due_at)

    await _process(db_session, FakeLLMProvider([enrichment_result()]), fake_clock)

    [card] = await _cards(db_session, term.id)
    assert (card.id, card.term_ready_at, card.due_at) == before
    assert (card.phase, card.stability, card.reps, card.lapses, card.front_cursor) == (
        Phase.REVIEW,
        12.5,
        4,
        1,
        3,
    )
    assert card.version == 5


async def test_revision_rises_when_the_result_is_applied(
    db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    user = await _user(db_session)
    recognized = await _pending(db_session, user, "give up")
    unrecognized = await _pending(db_session, user, "asdf")
    assert recognized.enrichment_revision == 0

    await _process(db_session, FakeLLMProvider([enrichment_result()]), fake_clock)
    await _process(db_session, FakeLLMProvider([fake_result('{"recognized": false}')]), fake_clock)

    for term in (recognized, unrecognized):
        stored = await _reload(db_session, term.id)
        assert stored is not None
        assert stored.enrichment_revision == 1


async def test_unrecognized_does_not_create_a_card(
    db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    user = await _user(db_session)
    term = await _pending(db_session, user, "asdf")

    await _process(db_session, FakeLLMProvider([fake_result('{"recognized": false}')]), fake_clock)

    assert await _cards(db_session, term.id) == []


async def test_unrecognized_keeps_an_existing_card(
    db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    user = await _user(db_session)
    term = await _pending(db_session, user, "asdf")
    await _add_enrichment(db_session, term)
    existing = await make_card(db_session, term, reps=2, stability=3.0, difficulty=5.0)

    await _process(db_session, FakeLLMProvider([fake_result('{"recognized": false}')]), fake_clock)

    [card] = await _cards(db_session, term.id)
    assert (card.id, card.reps, card.stability) == (existing.id, 2, 3.0)


async def test_failed_processing_does_not_create_a_card(
    db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    user = await _user(db_session)
    term = await _pending(db_session, user, "give up")
    llm = FakeLLMProvider([LLMConfigError("invalid_api_key", "bad key")])

    outcome = await _process(db_session, llm, fake_clock)

    assert outcome == ProcessingOutcome.FAILED
    assert await _cards(db_session, term.id) == []


async def test_invalid_sentence_sense_gets_a_repair_call(
    db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    user = await _user(db_session)
    term = await _pending(db_session, user, "give up")
    bad = enrichment_result(
        example_sentences=[
            {
                "text": f"Sentence {i} with give up.",
                "translation_pt": "Frase.",
                "sense": 3,
                "used_form": "give up",
            }
            for i in range(1, 4)
        ]
    )
    llm = FakeLLMProvider([bad, enrichment_result()])

    outcome = await _process(db_session, llm, fake_clock)

    assert outcome == ProcessingOutcome.READY
    [repair] = llm.calls[1].history
    assert "example_sentences.0: references sense 3, which does not exist" in (
        repair.repair_instruction
    )
    assert [s.sense_index for s in await _sentences(db_session, term.id)] == [0, 1, 0]
    assert len(await _cards(db_session, term.id)) == 1


# --- não reconhecido (RF-012) ---


async def test_unrecognized_removes_enrichment_and_ai_sentences(
    db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    user = await _user(db_session)
    other = await _pending(db_session, user, "asd", status=TermStatus.READY)
    term = await _pending(db_session, user, "asdf", occurrences=1, context_sentence="asdf!")
    await _add_enrichment(db_session, term)
    term.merge_target_id = other.id
    await db_session.execute(
        update(Occurrence).where(Occurrence.term_id == term.id).values(sense_index=0)
    )
    llm = FakeLLMProvider([fake_result('{"recognized": false}')])

    outcome = await _process(db_session, llm, fake_clock)

    assert outcome == ProcessingOutcome.UNRECOGNIZED
    stored = await _reload(db_session, term.id)
    assert stored is not None
    assert (stored.status, stored.merge_target_id) == (TermStatus.UNRECOGNIZED, None)
    assert await _enrichment(db_session, term.id) is None
    assert [s.text for s in await _sentences(db_session, term.id)] == ["Mine."]
    assert [o.sense_index for o in await _occurrences(db_session, term.id)] == [None]
    [log] = await _logs(db_session, user)
    assert log.processing_outcome == ProcessingOutcome.UNRECOGNIZED


# --- resposta inválida (RN-008) ---


async def test_invalid_response_gets_one_repair_call(
    db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    user = await _user(db_session)
    term = await _pending(db_session, user, "give up")
    llm = FakeLLMProvider([fake_result("not json"), enrichment_result()])

    outcome = await _process(db_session, llm, fake_clock)

    assert outcome == ProcessingOutcome.READY
    assert llm.calls[0].history == []
    [repair] = llm.calls[1].history
    assert repair.previous_response == "not json"
    assert "invalid" in repair.repair_instruction
    logs = await _logs(db_session, user)
    assert [log.operation for log in logs] == [
        ProviderOperation.ENRICH_TERM,
        ProviderOperation.ENRICH_TERM_REPAIR,
    ]
    assert {log.processing_outcome for log in logs} == {ProcessingOutcome.READY}
    stored = await _reload(db_session, term.id)
    assert stored is not None and stored.status == TermStatus.READY


async def test_two_invalid_responses_fail_and_keep_previous_enrichment(
    db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    user = await _user(db_session)
    term = await _pending(db_session, user, "give up")
    await _add_enrichment(db_session, term)
    llm = FakeLLMProvider([fake_result("not json"), fake_result("{}")])

    outcome = await _process(db_session, llm, fake_clock)

    assert outcome == ProcessingOutcome.FAILED
    stored = await _reload(db_session, term.id)
    assert stored is not None
    assert (stored.status, stored.processing_id) == (TermStatus.FAILED, None)
    enrichment = await _enrichment(db_session, term.id)
    assert enrichment is not None and enrichment.provider == "old"
    assert [s.text for s in await _sentences(db_session, term.id)] == ["Old AI.", "Mine."]
    assert {log.processing_outcome for log in await _logs(db_session, user)} == {
        ProcessingOutcome.FAILED
    }


# --- falhas do provedor (RN-009) ---


async def test_transient_failures_are_retried(
    db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    user = await _user(db_session)
    await _pending(db_session, user, "give up")
    llm = FakeLLMProvider([_transient(), _transient(), enrichment_result()])

    outcome = await _process(db_session, llm, fake_clock)

    assert outcome == ProcessingOutcome.READY
    logs = await _logs(db_session, user)
    assert [(log.success, log.error_code) for log in logs] == [
        (False, "503"),
        (False, "503"),
        (True, None),
    ]
    assert logs[0].estimated_cost_usd == 0


async def test_three_transient_failures_mark_failed(
    db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    user = await _user(db_session)
    term = await _pending(db_session, user, "give up")
    llm = FakeLLMProvider([_transient(), _transient(), _transient()])

    outcome = await _process(db_session, llm, fake_clock)

    assert outcome == ProcessingOutcome.FAILED
    assert len(llm.calls) == 3
    stored = await _reload(db_session, term.id)
    assert stored is not None and stored.status == TermStatus.FAILED
    assert len(await _logs(db_session, user)) == 3


async def test_config_error_fails_without_retry(
    db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    user = await _user(db_session)
    await _pending(db_session, user, "give up")
    llm = FakeLLMProvider([LLMConfigError("401", "API key not valid")])

    outcome = await _process(db_session, llm, fake_clock)

    assert outcome == ProcessingOutcome.FAILED
    assert len(llm.calls) == 1
    [log] = await _logs(db_session, user)
    assert (log.success, log.error_code, log.error_message) == (False, "401", "API key not valid")


# --- limite diário (RN-014) ---


async def _set_limit(db: AsyncSession, user: User, limit: str) -> None:
    db.add(UserSettings(user_id=user.id, daily_cost_limit_usd=Decimal(limit)))
    await db.flush()


async def test_claim_uses_the_level_of_the_term_language(
    db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    user = await _user(db_session)
    await make_user_language(db_session, user, Language.EN, cefr_level="C1")
    await make_user_language(db_session, user, Language.KO, cefr_level="A1", active=False)
    await _pending(db_session, user, "사과", language=Language.KO)

    claimed = await claim_next(db_session, fake_clock.now())

    assert claimed is not None
    assert "Learner level (CEFR): A1" in claimed.prompt.user


async def test_claim_skips_user_with_daily_limit_reached(
    db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    user = await _user(db_session)
    await _set_limit(db_session, user, "0.00")
    await _pending(db_session, user, "give up")

    assert await claim_next(db_session, fake_clock.now()) is None


async def test_limit_reached_between_attempts_returns_term_to_queue(
    db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    user = await _user(db_session)
    await _set_limit(db_session, user, "0.01")
    term = await _pending(db_session, user, "give up")
    # 100.000 tokens de entrada a US$ 0,10/M = US$ 0,01: atinge o limite.
    llm = FakeLLMProvider([_transient(input_tokens=100_000)])

    outcome = await _process(db_session, llm, fake_clock)

    assert outcome is None
    assert len(llm.calls) == 1
    stored = await _reload(db_session, term.id)
    assert stored is not None
    assert (stored.status, stored.queued_at, stored.processing_id) == (
        TermStatus.PENDING,
        QUEUED_AT,
        None,
    )
    [log] = await _logs(db_session, user)
    assert log.processing_outcome is None


async def test_call_that_exceeds_the_limit_is_accepted(
    db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    user = await _user(db_session)
    await _set_limit(db_session, user, "0.01")
    await _pending(db_session, user, "give up")
    big = enrichment_result()
    llm = FakeLLMProvider([LLMResult(big.text, 500_000, 500_000, 800)])

    assert await _process(db_session, llm, fake_clock) == ProcessingOutcome.READY
    [log] = await _logs(db_session, user)
    assert log.estimated_cost_usd == Decimal("0.25")


# --- mudanças durante a chamada (RN-010) ---


async def test_term_deleted_during_call_is_not_recreated(
    db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    user = await _user(db_session)
    term = await _pending(db_session, user, "give up")

    async def delete_term(_: FakeCall) -> None:
        await db_session.execute(delete(Term).where(Term.id == term.id))
        await db_session.commit()

    llm = FakeLLMProvider([enrichment_result()], on_call=delete_term)

    assert await _process(db_session, llm, fake_clock) is None
    assert await _reload(db_session, term.id) is None
    assert await _enrichment(db_session, term.id) is None
    [log] = await _logs(db_session, user)
    assert (log.term_id, log.processing_outcome) == (None, None)


async def test_trigger_during_call_requeues_after_finishing(
    db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    user = await _user(db_session)
    term = await _pending(db_session, user, "give up")

    async def new_occurrence(_: FakeCall) -> None:
        await db_session.execute(
            update(Term).where(Term.id == term.id).values(reprocess_requested=True)
        )
        await db_session.commit()
        fake_clock.advance(timedelta(minutes=1))

    llm = FakeLLMProvider([enrichment_result()], on_call=new_occurrence)

    assert await _process(db_session, llm, fake_clock) == ProcessingOutcome.READY
    stored = await _reload(db_session, term.id)
    assert stored is not None
    assert (stored.status, stored.queued_at, stored.reprocess_requested) == (
        TermStatus.PENDING,
        fake_clock.now(),
        False,
    )
    assert await _enrichment(db_session, term.id) is not None


# --- ordem da fila (RN-013) ---


async def test_queue_order_is_queued_at_then_id(
    db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    user = await _user(db_session)
    later = await _pending(db_session, user, "c", queued_at=QUEUED_AT + timedelta(1))
    first = await _pending(db_session, user, "a")
    second = await _pending(db_session, user, "b")

    claimed = [await claim_next(db_session, fake_clock.now()) for _ in range(3)]

    assert [c.term_id for c in claimed if c] == [first.id, second.id, later.id]
    assert await claim_next(db_session, fake_clock.now()) is None


async def test_user_with_limit_reached_does_not_block_others(
    db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    blocked = await _user(db_session)
    await _set_limit(db_session, blocked, "0.00")
    await _pending(db_session, blocked, "give up")
    other = await _user(db_session, "other-process@example.com")
    term = await _pending(db_session, other, "give up", queued_at=QUEUED_AT + timedelta(1))

    claimed = await claim_next(db_session, fake_clock.now())

    assert claimed is not None and claimed.term_id == term.id


# --- SKIP LOCKED (commits reais) ---


@pytest_asyncio.fixture
async def committed_terms(engine: AsyncEngine) -> AsyncIterator[list[uuid.UUID]]:
    sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
    async with sessionmaker() as db:
        user = await _user(db, "skip-locked@example.com")
        first = await _pending(db, user, "a")
        second = await _pending(db, user, "b")
        ids = [first.id, second.id]
        await db.commit()
    try:
        yield ids
    finally:
        async with sessionmaker() as db:
            await db.execute(delete(User).where(User.id == user.id))
            await db.commit()


async def test_claim_skips_term_locked_by_another_session(
    engine: AsyncEngine, committed_terms: list[uuid.UUID], fake_clock: FakeClock
) -> None:
    sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
    async with sessionmaker() as holder, sessionmaker() as claimer:
        await holder.execute(select(Term).where(Term.id == committed_terms[0]).with_for_update())

        claimed = await asyncio.wait_for(claim_next(claimer, fake_clock.now()), timeout=5)

        assert claimed is not None and claimed.term_id == committed_terms[1]
        await holder.rollback()


async def test_korean_term_is_processed_with_the_korean_schema(
    db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    user = await _user(db_session)
    await make_user_language(db_session, user, Language.EN)
    await make_user_language(db_session, user, Language.KO, cefr_level="A1", active=False)
    term = await _pending(db_session, user, "먹다", language=Language.KO)
    llm = FakeLLMProvider([fake_result(json.dumps(korean_enrichment_response()))])

    outcome = await _process(db_session, llm, fake_clock)

    assert outcome == ProcessingOutcome.READY
    assert "Language: Korean" in llm.calls[0].user
    assert "## Korean" in llm.calls[0].system
    enrichment = await _enrichment(db_session, term.id)
    assert enrichment is not None
    assert enrichment.prompt_version == "enrich_term.v5.ko"
    assert enrichment.payload["romanization"] == "meokda"
    assert enrichment.payload["speech_forms"]["polite"] == "먹어요"
    assert "ipa_us" not in enrichment.payload
    assert [s.used_form for s in await _sentences(db_session, term.id)] == ["먹어요"] * 3


async def test_english_answer_for_a_korean_term_is_repaired_and_then_fails(
    db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    user = await _user(db_session)
    await make_user_language(db_session, user, Language.KO, cefr_level="A1")
    term = await _pending(db_session, user, "apple", language=Language.KO)
    llm = FakeLLMProvider([enrichment_result("apple"), enrichment_result("apple")])

    outcome = await _process(db_session, llm, fake_clock)

    assert outcome == ProcessingOutcome.FAILED
    assert len(llm.calls) == 2
    stored = await _reload(db_session, term.id)
    assert stored is not None and stored.status == TermStatus.FAILED


async def test_korean_term_unrecognized_when_the_ai_says_so(
    db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    user = await _user(db_session)
    await make_user_language(db_session, user, Language.KO, cefr_level="A1")
    term = await _pending(db_session, user, "apple", language=Language.KO)
    llm = FakeLLMProvider([fake_result('{"recognized": false}')])

    outcome = await _process(db_session, llm, fake_clock)

    assert outcome == ProcessingOutcome.UNRECOGNIZED
    stored = await _reload(db_session, term.id)
    assert stored is not None and stored.status == TermStatus.UNRECOGNIZED


@pytest.mark.parametrize(("language", "text"), [(Language.EN, "apple"), (Language.KO, "사과")])
async def test_interest_topics_and_text_reach_the_prompt(
    db_session: AsyncSession, language: Language, text: str
) -> None:
    user = await _user(db_session)
    db_session.add(
        UserSettings(user_id=user.id, interests="futebol", interest_topics=["music", "travel"])
    )
    await _pending(db_session, user, text, language=language)

    claimed = await claim_next(db_session, FakeClock(QUEUED_AT).now())

    assert claimed is not None
    assert "Learner interests: travel, music, futebol" in claimed.prompt.user


def _intent_result(*sentence_senses: int) -> LLMResult:
    sentences = [
        {
            "text": f"Sentence {i} with sleeve.",
            "translation_pt": f"Frase {i}.",
            "sense": sense,
            "used_form": "sleeve",
        }
        for i, sense in enumerate(sentence_senses, start=1)
    ]
    return enrichment_result(
        "sleeve",
        term_type="word",
        occurrence_senses=[{"occurrence": 1, "sense": 2}],
        example_sentences=sentences,
    )


async def test_intended_meaning_is_assigned_and_kept_when_reprocessed(
    db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    user = await _user(db_session)
    term = await _pending(
        db_session, user, "sleeve", occurrences=1, source_text_pt="manga da roupa"
    )
    llm = FakeLLMProvider([_intent_result(1, 2, 1), _intent_result(1, 2, 2)])

    for _ in range(2):
        assert await _process(db_session, llm, fake_clock) == ProcessingOutcome.READY

        [occurrence] = await _occurrences(db_session, term.id)
        assert occurrence.sense_index == 1
        enrichment = await _enrichment(db_session, term.id)
        assert enrichment is not None
        assert enrichment.prompt_version == "enrich_term.v5.en.intent1"
        await db_session.execute(
            update(Term).where(Term.id == term.id).values(status=TermStatus.PENDING)
        )

    assert all('1. "manga da roupa"' in call.user for call in llm.calls)


async def test_intended_meaning_stays_out_of_the_logs(
    db_session: AsyncSession, fake_clock: FakeClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(process, "logger", structlog.get_logger(process.__name__))
    user = await _user(db_session)
    marker = "texto-marcador-9q"
    term = await _pending(db_session, user, "sleeve", occurrences=1, source_text_pt=marker)
    llm = FakeLLMProvider([_intent_result(1, 1, 1), _intent_result(1, 1, 1)])

    with capture_logs() as logs:
        assert await _process(db_session, llm, fake_clock) == ProcessingOutcome.FAILED

    assert any(entry["event"] == "enrichment_failed" for entry in logs)
    assert marker not in str(logs)
    assert marker not in str(
        [(log.error_code, log.error_message) for log in await _logs(db_session, user)]
    )
    assert await _enrichment(db_session, term.id) is None
