"""Geração do material dos exercícios no worker (RF-015, RF-016, RN-012, RN-013, §5.2, §5.4)."""

import json
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import (
    ExampleSentence,
    GapSentence,
    Occurrence,
    ProviderCallLog,
    Term,
    TermDistractors,
    TermEnrichment,
    User,
    UserSettings,
)
from app.application.enrichment.process import ProcessingConfig
from app.application.exercises.process import (
    claim_next_material,
    process_next_material,
    reset_interrupted_material,
)
from app.domain.enrichment import SentenceOrigin
from app.domain.exercises import MaterialStatus
from app.domain.languages import Language
from app.domain.terms import TermStatus
from app.ports.llm import LLMConfigError, LLMTransientError
from tests.factories import (
    make_call_log,
    make_card,
    make_card_in_tier,
    make_enrichment,
    make_gap_sentence,
    make_term,
    make_term_distractors,
    make_user_language,
    set_daily_limit,
    single_session_factory,
)
from tests.fakes.clock import FakeClock
from tests.fakes.llm import FakeCall, FakeLLMProvider, fake_result

CONFIG = ProcessingConfig(Decimal("0.10"), Decimal("0.40"), retry_base_seconds=0)
NOW = datetime(2026, 12, 7, 15, tzinfo=UTC)
PENDING = MaterialStatus.PENDING
GENERATING = MaterialStatus.GENERATING

GOOD_DISTRACTORS = fake_result(json.dumps({"distractors": ["inveja", "vergonha", "raiva"]}))
GOOD_GAP = fake_result(
    json.dumps(
        {
            "sentence": "Please don't give up now.",
            "parts": ["give", "up"],
            "translation_pt": "Por favor, não desista agora.",
            "translation_term": "desista",
            "dictionary_form": "give up",
            "other_forms": ["giving up"],
        }
    )
)


def _clock() -> FakeClock:
    return FakeClock(NOW)


async def _user(db: AsyncSession, email: str = "material@example.com") -> User:
    user = User(email=email, password_hash="x")
    db.add(user)
    await db.flush()
    return user


async def _term(db: AsyncSession, user: User, text: str = "give up") -> Term:
    term = await make_term(db, user, text)
    term.status = TermStatus.READY
    await make_enrichment(db, term)
    return term


async def _pending_distractors(
    db: AsyncSession, user: User, text: str = "give up", *, due: datetime | None = None
) -> TermDistractors:
    term = await _term(db, user, text)
    await make_card(db, term, due_at=due or NOW)
    return await make_term_distractors(db, term, status=PENDING)


async def _pending_gap(
    db: AsyncSession, user: User, text: str = "look after", *, due: datetime | None = None
) -> GapSentence:
    term = await _term(db, user, text)
    card = await make_card_in_tier(db, term, 3, due_at=due or NOW)
    return await make_gap_sentence(
        db, card, status=PENDING, enrichment_revision=term.enrichment_revision
    )


async def _reload[T: (TermDistractors, GapSentence)](db: AsyncSession, row: T) -> T | None:
    return await db.scalar(
        select(type(row)).where(type(row).id == row.id).execution_options(populate_existing=True)
    )


async def _logs(db: AsyncSession) -> list[ProviderCallLog]:
    rows = await db.scalars(select(ProviderCallLog).order_by(ProviderCallLog.created_at))
    return list(rows)


async def _process(db: AsyncSession, llm: FakeLLMProvider) -> bool:
    return await process_next_material(single_session_factory(db), llm, _clock(), CONFIG)


async def test_claims_pending_of_the_card_due_first_across_tables(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    distractors = await _pending_distractors(db_session, user, due=NOW + timedelta(days=2))
    gap = await _pending_gap(db_session, user, due=NOW + timedelta(days=1))

    first = await claim_next_material(db_session, NOW)
    assert first is not None
    assert first.row_id == gap.id
    assert (await _reload(db_session, gap)).status == "generating"  # type: ignore[union-attr]
    assert (await _reload(db_session, distractors)).status == "pending"  # type: ignore[union-attr]

    second = await claim_next_material(db_session, NOW)
    assert second is not None and second.row_id == distractors.id
    assert await claim_next_material(db_session, NOW) is None


async def test_tie_prefers_distractors(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    await _pending_gap(db_session, user)
    distractors = await _pending_distractors(db_session, user)

    claimed = await claim_next_material(db_session, NOW)

    assert claimed is not None and claimed.row_id == distractors.id


async def test_user_over_the_daily_limit_is_skipped(db_session: AsyncSession) -> None:
    blocked = await _user(db_session, "blocked@example.com")
    free = await _user(db_session, "free@example.com")
    await set_daily_limit(db_session, blocked, "0.01")
    await make_call_log(db_session, blocked, "0.01", NOW - timedelta(hours=1))
    await _pending_distractors(db_session, blocked, "give up", due=NOW - timedelta(days=1))
    mine = await _pending_distractors(db_session, free, "look after")

    claimed = await claim_next_material(db_session, NOW)

    assert claimed is not None and claimed.row_id == mine.id


async def test_limit_reached_midway_returns_to_pending(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    await set_daily_limit(db_session, user, "0.01")
    await make_call_log(db_session, user, "0.0096", NOW - timedelta(hours=1))
    row = await _pending_distractors(db_session, user)
    llm = FakeLLMProvider([fake_result("not json")])  # 0,0005 USD: o gasto chega ao limite

    assert await _process(db_session, llm)

    reloaded = await _reload(db_session, row)
    assert reloaded is not None and (reloaded.status, reloaded.processing_id) == ("pending", None)
    assert len(llm.calls) == 1


async def test_valid_distractors_become_ready(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    row = await _pending_distractors(db_session, user)
    llm = FakeLLMProvider([GOOD_DISTRACTORS])

    assert await _process(db_session, llm)

    reloaded = await _reload(db_session, row)
    assert reloaded is not None
    assert reloaded.status == "ready"
    assert reloaded.options == ["inveja", "vergonha", "raiva"]
    assert (reloaded.model, reloaded.prompt_version) == ("fake-model", "distractors.v2.en")
    assert reloaded.processing_id is None and reloaded.ready_at == NOW
    (log,) = await _logs(db_session)
    assert (log.operation, log.term_id, log.processing_outcome) == (
        "distractors",
        row.term_id,
        None,
    )
    assert "Term: give up" in llm.calls[0].user


async def test_valid_gap_sentence_becomes_ready_with_positions(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    row = await _pending_gap(db_session, user, "give up")
    llm = FakeLLMProvider([GOOD_GAP])

    assert await _process(db_session, llm)

    reloaded = await _reload(db_session, row)
    assert reloaded is not None
    assert reloaded.status == "ready"
    assert reloaded.text == "Please don't give up now."
    assert reloaded.parts == [[13, 17], [18, 20]]
    assert reloaded.other_forms == ["giving up"]
    assert reloaded.translation_highlight == [15, 22]
    assert reloaded.sense_index == 0
    assert reloaded.prompt_version == "gap_sentence.v1.en"
    (log,) = await _logs(db_session)
    assert log.operation == "gap_sentence"


async def test_gap_sentence_trains_the_intended_sense(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    row = await _pending_gap(db_session, user, "give up")
    card_term = await db_session.scalar(select(Term).where(Term.user_id == user.id))
    assert card_term is not None
    db_session.add(
        Occurrence(
            term_id=card_term.id,
            original_text="give up",
            captured_at=NOW,
            sense_index=1,
            source_text_pt="largar",
        )
    )
    db_session.add_all(
        ExampleSentence(
            term_id=card_term.id,
            text=f"Give up {sense}.",
            origin=SentenceOrigin.AI_GENERATED,
            position=sense,
            sense_index=sense,
        )
        for sense in (0, 1)
    )
    await db_session.flush()

    assert await _process(db_session, FakeLLMProvider([GOOD_GAP]))

    reloaded = await _reload(db_session, row)
    assert reloaded is not None
    assert (reloaded.status, reloaded.sense_index) == ("ready", 1)


async def test_invalid_then_repaired_logs_two_calls(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    row = await _pending_distractors(db_session, user)
    bad = fake_result(json.dumps({"distractors": ["desistir", "vergonha", "raiva"]}))
    llm = FakeLLMProvider([bad, GOOD_DISTRACTORS])

    assert await _process(db_session, llm)

    reloaded = await _reload(db_session, row)
    assert reloaded is not None and reloaded.status == "ready"
    assert [log.operation for log in await _logs(db_session)] == [
        "distractors",
        "distractors_repair",
    ]
    assert llm.calls[1].history and "translation" in llm.calls[1].history[0].repair_instruction


async def test_invalid_twice_fails(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    row = await _pending_gap(db_session, user, "give up")
    llm = FakeLLMProvider([fake_result("{}"), fake_result("{}")])

    assert await _process(db_session, llm)

    reloaded = await _reload(db_session, row)
    assert reloaded is not None
    assert (reloaded.status, reloaded.last_error_code, reloaded.processing_id) == (
        "failed",
        "invalid_response",
        None,
    )
    assert [log.operation for log in await _logs(db_session)] == [
        "gap_sentence",
        "gap_sentence_repair",
    ]


async def test_three_transient_errors_fail(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    row = await _pending_distractors(db_session, user)
    errors = [LLMTransientError("unavailable", "down")] * 3
    llm = FakeLLMProvider(errors)

    assert await _process(db_session, llm)

    reloaded = await _reload(db_session, row)
    assert reloaded is not None
    assert (reloaded.status, reloaded.last_error_code) == ("failed", "unavailable")
    assert len(await _logs(db_session)) == 3


async def test_config_error_fails_without_retry(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    row = await _pending_distractors(db_session, user)
    llm = FakeLLMProvider([LLMConfigError("invalid_api_key", "bad key")])

    assert await _process(db_session, llm)

    reloaded = await _reload(db_session, row)
    assert reloaded is not None
    assert (reloaded.status, reloaded.last_error_code) == ("failed", "invalid_api_key")
    assert len(llm.calls) == 1


async def test_revision_changed_during_call_discards_result(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    row = await _pending_distractors(db_session, user)

    async def edit(_: FakeCall) -> None:
        await db_session.execute(
            update(Term)
            .where(Term.id == row.term_id)
            .values(enrichment_revision=Term.enrichment_revision + 1)
        )
        await db_session.commit()

    llm = FakeLLMProvider([GOOD_DISTRACTORS], on_call=edit)

    assert await _process(db_session, llm)

    reloaded = await _reload(db_session, row)
    assert reloaded is not None
    assert (reloaded.status, reloaded.options, reloaded.processing_id) == ("pending", None, None)
    assert len(await _logs(db_session)) == 1


async def test_row_deleted_during_call_is_discarded(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    row = await _pending_gap(db_session, user, "give up")

    async def delete_row(_: FakeCall) -> None:
        await db_session.execute(delete(GapSentence).where(GapSentence.id == row.id))
        await db_session.commit()

    llm = FakeLLMProvider([GOOD_GAP], on_call=delete_row)

    assert await _process(db_session, llm)

    assert await _reload(db_session, row) is None
    (log,) = await _logs(db_session)
    assert log.term_id is not None


async def test_term_deleted_during_call_is_discarded(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    row = await _pending_distractors(db_session, user)

    async def delete_term(_: FakeCall) -> None:
        await db_session.execute(delete(Term).where(Term.id == row.term_id))
        await db_session.commit()

    llm = FakeLLMProvider([GOOD_DISTRACTORS], on_call=delete_term)

    assert await _process(db_session, llm)

    (log,) = await _logs(db_session)
    assert log.term_id is None


async def test_stale_pending_row_waits_for_reconciliation(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    row = await _pending_distractors(db_session, user)
    row.enrichment_revision = -1
    await db_session.flush()

    assert await claim_next_material(db_session, NOW) is None


async def test_no_pending_material_returns_false(db_session: AsyncSession) -> None:
    assert not await _process(db_session, FakeLLMProvider())


async def test_reset_interrupted_material(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    distractors = await _pending_distractors(db_session, user, "give up")
    gap = await _pending_gap(db_session, user, "look after")
    ready = await make_term_distractors(db_session, await _term(db_session, user, "carry on"))
    for row in (distractors, gap):
        row.status = GENERATING.value
        row.processing_id = uuid.uuid4()
    await db_session.flush()

    assert await reset_interrupted_material(db_session) == 2

    for row in (distractors, gap):
        reloaded = await _reload(db_session, row)
        assert reloaded is not None and (reloaded.status, reloaded.processing_id) == (
            "pending",
            None,
        )
    unchanged = await _reload(db_session, ready)
    assert unchanged is not None and unchanged.status == "ready"


async def test_malformed_payload_marks_row_failed_and_queue_moves_on(
    db_session: AsyncSession,
) -> None:
    user = await _user(db_session)
    poisoned = await _pending_distractors(db_session, user, "give up", due=NOW - timedelta(days=1))
    healthy = await _pending_distractors(db_session, user, "look after", due=NOW)
    poisoned_id, healthy_id, poisoned_term_id = poisoned.id, healthy.id, poisoned.term_id
    await db_session.execute(
        update(TermEnrichment)
        .where(TermEnrichment.term_id == poisoned_term_id)
        .values(payload={"senses": [{"translation_pt": "desistir"}]})
    )
    await db_session.commit()
    llm = FakeLLMProvider()

    assert await _process(db_session, llm)

    failed = await db_session.get(TermDistractors, poisoned_id, populate_existing=True)
    assert failed is not None
    assert failed.status == MaterialStatus.FAILED
    assert failed.last_error_code == "unexpected_error"
    assert failed.processing_id is None
    untouched = await db_session.get(TermDistractors, healthy_id, populate_existing=True)
    assert untouched is not None
    assert untouched.status == MaterialStatus.PENDING
    assert llm.calls == []


@pytest.mark.parametrize(("language", "text"), [(Language.EN, "give up"), (Language.KO, "먹다")])
async def test_interest_topics_and_text_reach_the_gap_prompt(
    db_session: AsyncSession, language: Language, text: str
) -> None:
    user = await _user(db_session)
    db_session.add(
        UserSettings(user_id=user.id, interests="futebol", interest_topics=["music", "travel"])
    )
    term = await make_term(db_session, user, text, language=language)
    term.status = TermStatus.READY
    await make_enrichment(db_session, term)
    if language is Language.KO:
        await make_user_language(db_session, user, language)
    card = await make_card_in_tier(db_session, term, 3, due_at=NOW)
    await make_gap_sentence(
        db_session, card, status=PENDING, enrichment_revision=term.enrichment_revision
    )

    claimed = await claim_next_material(db_session, NOW)

    assert claimed is not None
    assert "Learner interests: travel, music, futebol" in claimed.prompt.user
