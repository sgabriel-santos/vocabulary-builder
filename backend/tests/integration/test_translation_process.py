"""Tradução das frases de contexto no worker (RF-001, RN-002 a RN-011)."""

import json
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import (
    ExampleSentence,
    Occurrence,
    OccurrenceTranslation,
    ProviderCallLog,
    Term,
    TermEnrichment,
    User,
)
from app.application.enrichment.process import ProcessingConfig
from app.application.translations.process import (
    TranslationOutcome,
    claim_next_translation,
    process_next_translation,
    reset_interrupted_translations,
)
from app.domain.exercises import MaterialStatus
from app.domain.languages import Language
from app.domain.terms import TermStatus
from app.ports.llm import LLMConfigError, LLMResult, LLMTransientError
from tests.factories import (
    make_enrichment,
    make_occurrence_translation,
    make_term,
    set_daily_limit,
    single_session_factory,
)
from tests.fakes.clock import FakeClock
from tests.fakes.llm import FakeCall, FakeLLMProvider, fake_result

CONFIG = ProcessingConfig(Decimal("0.10"), Decimal("0.40"), retry_base_seconds=0)
NOW = datetime(2026, 12, 7, 15, tzinfo=UTC)
SENTENCE = "Never give up."
PENDING = MaterialStatus.PENDING


def _translation(text: str = "Nunca desista.") -> LLMResult:
    return fake_result(json.dumps({"translation_pt": text}))


async def _user(db: AsyncSession, email: str = "translation@example.com") -> User:
    user = User(email=email, password_hash="x")
    db.add(user)
    await db.flush()
    return user


async def _pending(
    db: AsyncSession,
    user: User,
    text: str = "give up",
    sentence: str = SENTENCE,
    *,
    language: Language = Language.EN,
    captured_at: datetime = NOW,
    sense_index: int | None = None,
) -> OccurrenceTranslation:
    term = await make_term(
        db,
        user,
        text,
        occurrences=[captured_at],
        context_sentence=sentence,
        language=language,
    )
    term.status = TermStatus.READY
    await make_enrichment(db, term)
    occurrence = await db.scalar(select(Occurrence).where(Occurrence.term_id == term.id))
    assert occurrence is not None
    occurrence.sense_index = sense_index
    row = await make_occurrence_translation(db, occurrence, status=PENDING)
    await db.commit()
    return row


async def _reload(db: AsyncSession, row: OccurrenceTranslation) -> OccurrenceTranslation:
    found = await db.scalar(
        select(OccurrenceTranslation)
        .where(OccurrenceTranslation.id == row.id)
        .execution_options(populate_existing=True)
    )
    assert found is not None
    return found


async def _operations(db: AsyncSession) -> list[str]:
    rows = await db.scalars(select(ProviderCallLog.operation).order_by(ProviderCallLog.id))
    return list(rows)


async def _process(db: AsyncSession, llm: FakeLLMProvider) -> TranslationOutcome | None:
    return await process_next_translation(single_session_factory(db), llm, FakeClock(NOW), CONFIG)


def _state(row: OccurrenceTranslation) -> tuple[str, int, uuid.UUID | None]:
    return row.status, row.failed_days, row.processing_id


async def test_stores_the_translation_with_model_and_version(db_session: AsyncSession) -> None:
    row = await _pending(db_session, await _user(db_session), sense_index=1)
    llm = FakeLLMProvider([_translation()])

    assert await _process(db_session, llm) is TranslationOutcome.READY

    saved = await _reload(db_session, row)
    assert (saved.translation_pt, saved.model, saved.prompt_version) == (
        "Nunca desista.",
        "fake-model",
        "context_translation.v1.en",
    )
    assert (saved.status, saved.processing_id, saved.ready_at) == ("ready", None, NOW)
    assert "Term as seen in the sentence: give up" in llm.calls[0].user
    assert "largar" in llm.calls[0].user
    assert f"<<<\n{SENTENCE}\n>>>" in llm.calls[0].user
    assert await _operations(db_session) == ["translate_context"]
    assert await _process(db_session, llm) is None


@pytest.mark.parametrize("sense_index", [None, 9])
async def test_missing_or_out_of_range_sense_is_unknown(
    db_session: AsyncSession, sense_index: int | None
) -> None:
    await _pending(
        db_session,
        await _user(db_session),
        "먹다",
        "밥을 먹어요.",
        language=Language.KO,
        sense_index=sense_index,
    )
    llm = FakeLLMProvider([_translation("Eu como arroz.")])

    assert await _process(db_session, llm) is TranslationOutcome.READY
    assert "Language: Korean" in llm.calls[0].user
    assert "Meaning in this sentence: unknown" in llm.calls[0].user


async def test_latest_capture_goes_first(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    old = await _pending(db_session, user, "old", captured_at=NOW - timedelta(days=30))
    recent = await _pending(db_session, user, "recent", captured_at=NOW)

    first = await claim_next_translation(db_session, NOW)
    second = await claim_next_translation(db_session, NOW)

    assert first is not None and second is not None
    assert [first.row_id, second.row_id] == [recent.id, old.id]
    assert await claim_next_translation(db_session, NOW) is None


@pytest.mark.parametrize("status", [TermStatus.PENDING, TermStatus.ENRICHING])
async def test_term_back_in_enrichment_is_not_claimed(
    db_session: AsyncSession, status: TermStatus
) -> None:
    row = await _pending(db_session, await _user(db_session))
    term = await db_session.scalar(
        select(Term).join(Occurrence).where(Occurrence.id == row.occurrence_id)
    )
    assert term is not None
    term.status = status
    await db_session.commit()

    assert await claim_next_translation(db_session, NOW) is None


async def test_user_at_the_daily_limit_is_skipped(db_session: AsyncSession) -> None:
    blocked = await _user(db_session, "blocked@example.com")
    await set_daily_limit(db_session, blocked, "0")
    held = await _pending(db_session, blocked, captured_at=NOW)
    other = await _pending(db_session, await _user(db_session), captured_at=NOW - timedelta(days=1))
    llm = FakeLLMProvider([_translation()])

    assert await _process(db_session, llm) is TranslationOutcome.READY
    assert await _process(db_session, llm) is None
    assert (await _reload(db_session, other)).status == "ready"
    assert _state(await _reload(db_session, held)) == ("pending", 0, None)


async def test_limit_reached_midway_returns_to_the_queue(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    await set_daily_limit(db_session, user, "0.05")
    row = await _pending(db_session, user)
    llm = FakeLLMProvider([fake_result("nope", tokens_in=1_000_000)])

    assert await _process(db_session, llm) is TranslationOutcome.PAUSED
    assert _state(await _reload(db_session, row)) == ("pending", 0, None)


async def test_invalid_answer_is_repaired(db_session: AsyncSession) -> None:
    row = await _pending(db_session, await _user(db_session))
    llm = FakeLLMProvider([_translation(""), _translation()])

    assert await _process(db_session, llm) is TranslationOutcome.READY
    assert (await _reload(db_session, row)).translation_pt == "Nunca desista."
    assert llm.calls[1].history[0].previous_response == _translation("").text
    assert await _operations(db_session) == ["translate_context", "translate_context_repair"]


async def test_invalid_twice_fails_the_day(db_session: AsyncSession) -> None:
    row = await _pending(db_session, await _user(db_session))
    llm = FakeLLMProvider([fake_result("nope"), _translation("x" * 2001)])

    assert await _process(db_session, llm) is TranslationOutcome.FAILED

    saved = await _reload(db_session, row)
    assert _state(saved) == ("failed", 1, None)
    assert (saved.last_error_code, saved.updated_at) == ("invalid_response", NOW)


async def test_three_transient_errors_fail_the_day(db_session: AsyncSession) -> None:
    row = await _pending(db_session, await _user(db_session))
    llm = FakeLLMProvider([LLMTransientError("timeout", "slow") for _ in range(3)])

    assert await _process(db_session, llm) is TranslationOutcome.FAILED
    saved = await _reload(db_session, row)
    assert (_state(saved), saved.last_error_code) == (("failed", 1, None), "timeout")
    assert len(await _operations(db_session)) == 3


async def test_config_error_does_not_count_as_failure(db_session: AsyncSession) -> None:
    row = await _pending(db_session, await _user(db_session))
    llm = FakeLLMProvider([LLMConfigError("auth", "bad key")])

    assert await _process(db_session, llm) is TranslationOutcome.CONFIG_ERROR
    assert _state(await _reload(db_session, row)) == ("pending", 0, None)
    assert await _operations(db_session) == ["translate_context"]


async def test_unexpected_error_fails_the_row(db_session: AsyncSession) -> None:
    row = await _pending(db_session, await _user(db_session))

    async def boom(call: FakeCall) -> None:
        raise RuntimeError("boom")

    assert await _process(db_session, FakeLLMProvider(on_call=boom)) is TranslationOutcome.FAILED
    assert _state(await _reload(db_session, row)) == ("failed", 1, None)


async def test_sentence_edited_during_the_call_discards_the_result(
    db_session: AsyncSession,
) -> None:
    row = await _pending(db_session, await _user(db_session))

    async def edit(call: FakeCall) -> None:
        await db_session.execute(update(Occurrence).values(context_sentence="Don't give up."))
        await db_session.commit()

    llm = FakeLLMProvider([_translation()], on_call=edit)

    assert await _process(db_session, llm) is TranslationOutcome.DISCARDED
    saved = await _reload(db_session, row)
    assert (_state(saved), saved.translation_pt) == (("pending", 0, None), None)


@pytest.mark.parametrize("model", [OccurrenceTranslation, Occurrence, Term])
async def test_deletion_during_the_call_discards_the_result(
    db_session: AsyncSession, model: type[OccurrenceTranslation | Occurrence | Term]
) -> None:
    await _pending(db_session, await _user(db_session))

    async def remove(call: FakeCall) -> None:
        await db_session.execute(delete(model))
        await db_session.commit()

    llm = FakeLLMProvider([_translation()], on_call=remove)

    assert await _process(db_session, llm) is TranslationOutcome.DISCARDED
    assert list(await db_session.scalars(select(OccurrenceTranslation.id))) == []
    # O gasto é registrado mesmo com o termo excluído.
    assert await _operations(db_session) == ["translate_context"]


async def test_malformed_payload_does_not_block_the_queue(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    healthy = await _pending(db_session, user, "old", captured_at=NOW - timedelta(days=1))
    broken = await _pending(db_session, user, "broken", sense_index=0)
    occurrence = await db_session.get(Occurrence, broken.occurrence_id)
    assert occurrence is not None
    await db_session.execute(
        update(TermEnrichment)
        .where(TermEnrichment.term_id == occurrence.term_id)
        .values(payload={"senses": [{}]})
    )
    await db_session.commit()
    llm = FakeLLMProvider([_translation()])
    broken_id, healthy_id = broken.id, healthy.id  # o rollback da reserva expira os objetos

    assert await _process(db_session, llm) is TranslationOutcome.FAILED
    assert await _process(db_session, llm) is TranslationOutcome.READY

    rows = await db_session.execute(select(OccurrenceTranslation.id, OccurrenceTranslation.status))
    assert {r.id: r.status for r in rows} == {broken_id: "failed", healthy_id: "ready"}


async def test_translating_changes_nothing_else(db_session: AsyncSession) -> None:
    row = await _pending(db_session, await _user(db_session), sense_index=0)
    await db_session.execute(update(TermEnrichment).values(edited_by_user=True))
    await db_session.commit()

    async def snapshot() -> tuple[object, ...]:
        options = {"populate_existing": True}
        term = (await db_session.scalars(select(Term), execution_options=options)).one()
        enrichment = (
            await db_session.scalars(select(TermEnrichment), execution_options=options)
        ).one()
        occurrence = (await db_session.scalars(select(Occurrence), execution_options=options)).one()
        examples = list(await db_session.scalars(select(ExampleSentence.text)))
        return (
            term.status,
            term.enrichment_revision,
            enrichment.payload,
            enrichment.edited_by_user,
            occurrence.sense_index,
            occurrence.context_sentence,
            examples,
        )

    before = await snapshot()
    assert await _process(db_session, FakeLLMProvider([_translation()])) is TranslationOutcome.READY

    assert await snapshot() == before
    assert (await _reload(db_session, row)).status == "ready"


async def test_reset_returns_interrupted_rows_to_the_queue(db_session: AsyncSession) -> None:
    row = await _pending(db_session, await _user(db_session))
    assert await claim_next_translation(db_session, NOW) is not None

    assert await reset_interrupted_translations(db_session) == 1
    assert _state(await _reload(db_session, row)) == ("pending", 0, None)
