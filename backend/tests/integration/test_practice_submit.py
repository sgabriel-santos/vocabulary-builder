"""Envio protegido e concorrência (blueprint §5.3, FRD §6.1, RN-007, RN-014)."""

import asyncio
import json
from collections.abc import AsyncIterator
from decimal import Decimal
from typing import Any

import pytest
import pytest_asyncio
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.adapters.db.models import (
    PracticeAttempt,
    PracticeRound,
    PracticeRoundTerm,
    StudyDay,
    Term,
    User,
)
from app.application.practice import submit as submit_module
from app.application.practice.config import PracticeConfig
from app.application.practice.errors import PracticeRoundNotFound
from app.application.practice.submit import SubmitCommand, SubmitDeps, submit_attempt
from app.application.session import SessionFactory
from app.domain.audio import AudioConfig
from app.domain.enrichment import BUSINESS_TZ
from app.domain.languages import Language
from app.domain.review import Phase
from app.ports.llm import LLMResult
from tests.factories import make_card, make_practice_round, make_term, single_session_factory
from tests.fakes.audio_storage import InMemoryAudioStorage
from tests.fakes.clock import FakeClock
from tests.fakes.llm import FakeCall, FakeLLMProvider, fake_result
from tests.fakes.tts import FakeTTSProvider

CONFIG = PracticeConfig(
    input_usd_per_mtok=Decimal("0.30"),
    output_usd_per_mtok=Decimal("2.50"),
    retry_delay_seconds=0,
    recording_max_bytes=2_000_000,
)
AUDIO_CONFIG = AudioConfig(
    voices={Language.EN: "en-US-Chirp3-HD-Achird", Language.KO: None},
    usd_per_mchar=Decimal("30"),
    free_chars_per_month=900_000,
    stop_at_free_tier=True,
    retry_base_seconds=0,
    config_error_pause_seconds=600,
)
_REVIEWED: dict[str, Any] = {
    "phase": Phase.REVIEW,
    "step": None,
    "stability": 5.0,
    "difficulty": 5.0,
    "reps": 3,
}


def _valid(term_count: int = 1) -> LLMResult:
    evaluation = {
        "terms": [{"term": n, "verdict": "good"} for n in range(1, term_count + 1)],
        "corrections": [],
        "suggested_text": "I gave up.",
        "naturalness": "natural",
        "comment_pt": "Muito bom.",
    }
    return fake_result(json.dumps(evaluation))


def _deps(session_factory: SessionFactory, llm: FakeLLMProvider, clock: FakeClock) -> SubmitDeps:
    return SubmitDeps(
        session_factory,
        llm,
        FakeTTSProvider(),
        InMemoryAudioStorage(),
        clock,
        CONFIG,
        AUDIO_CONFIG,
    )


@pytest.fixture
async def user(db_session: AsyncSession) -> User:
    user = User(email="submit@example.com", password_hash="x")
    db_session.add(user)
    await db_session.flush()
    return user


async def _eligible(db: AsyncSession, user: User, text: str) -> Term:
    term = await make_term(db, user, text)
    await make_card(db, term, **_REVIEWED)
    return term


async def _count(db: AsyncSession, model: type) -> int:
    return await db.scalar(select(func.count()).select_from(model)) or 0


class _Gate:
    """Segura a chamada ao LLM até o teste liberar, avisando quando ela começou."""

    def __init__(self) -> None:
        self.entered = asyncio.Event()
        self.release = asyncio.Event()

    async def __call__(self, _: FakeCall) -> None:
        self.entered.set()
        await self.release.wait()


async def test_leaving_the_screen_does_not_cancel_the_evaluation(
    db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    term = await _eligible(db_session, user, "give up")
    gate = _Gate()
    llm = FakeLLMProvider([_valid()], on_call=gate)
    deps = _deps(single_session_factory(db_session), llm, fake_clock)
    cmd = SubmitCommand(round_id=None, term_ids=[term.id], text="I gave up.")

    request = asyncio.create_task(submit_attempt(deps, user_id=user.id, tz=BUSINESS_TZ, cmd=cmd))
    await gate.entered.wait()
    inflight = list(submit_module._INFLIGHT)
    request.cancel()  # o cliente saiu: a requisição é cancelada
    with pytest.raises(asyncio.CancelledError):
        await request
    gate.release.set()
    [result] = await asyncio.gather(*inflight)

    assert not submit_module._INFLIGHT
    stored = await db_session.scalar(select(PracticeAttempt))
    assert stored is not None
    assert (stored.id, stored.round_id) == (result.attempt.id, result.round_id)


async def test_term_deleted_during_the_evaluation_keeps_its_text(
    db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    kept = await _eligible(db_session, user, "grumpy")
    gone = await _eligible(db_session, user, "give up")

    async def _delete_term(_: FakeCall) -> None:
        await db_session.execute(delete(Term).where(Term.id == gone.id))

    llm = FakeLLMProvider([_valid(2)], on_call=_delete_term)
    deps = _deps(single_session_factory(db_session), llm, fake_clock)
    cmd = SubmitCommand(round_id=None, term_ids=[gone.id, kept.id], text="I gave up.")

    result = await submit_attempt(deps, user_id=user.id, tz=BUSINESS_TZ, cmd=cmd)

    rows = await db_session.execute(
        select(PracticeRoundTerm.position, PracticeRoundTerm.term_id, PracticeRoundTerm.term_text)
        .where(PracticeRoundTerm.round_id == result.round_id)
        .order_by(PracticeRoundTerm.position)
    )
    assert [tuple(r) for r in rows] == [(1, None, "give up"), (2, kept.id, "grumpy")]
    assert [t.term_text for t in result.attempt.evaluation.terms] == ["give up", "grumpy"]


async def test_round_deleted_during_the_evaluation_saves_nothing(
    db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    term = await _eligible(db_session, user, "give up")
    practice_round = await make_practice_round(db_session, user, [term])

    async def _delete_round(_: FakeCall) -> None:
        await db_session.execute(delete(PracticeRound).where(PracticeRound.id == practice_round.id))

    llm = FakeLLMProvider([_valid()], on_call=_delete_round)
    deps = _deps(single_session_factory(db_session), llm, fake_clock)
    cmd = SubmitCommand(round_id=practice_round.id, term_ids=None, text="I gave up.")

    with pytest.raises(PracticeRoundNotFound):
        await submit_attempt(deps, user_id=user.id, tz=BUSINESS_TZ, cmd=cmd)

    assert await _count(db_session, PracticeAttempt) == 0
    assert await _count(db_session, PracticeRound) == 0
    assert await _count(db_session, StudyDay) == 0


@pytest_asyncio.fixture
async def committed_round(engine: AsyncEngine) -> AsyncIterator[tuple[User, PracticeRound]]:
    """Rodada commitada de verdade (fora da transação com rollback); removida no fim."""
    sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
    async with sessionmaker() as db:
        user = User(email="submit-concurrency@example.com", password_hash="x")
        db.add(user)
        await db.flush()
        term = await _eligible(db, user, "give up")
        practice_round = await make_practice_round(db, user, [term])
        await db.commit()
    try:
        yield user, practice_round
    finally:
        async with sessionmaker() as db:
            await db.execute(delete(User).where(User.id == user.id))
            await db.commit()


async def test_concurrent_resubmits_create_two_attempts(
    engine: AsyncEngine, committed_round: tuple[User, PracticeRound], fake_clock: FakeClock
) -> None:
    user, practice_round = committed_round
    sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
    gate = _Gate()
    llm = FakeLLMProvider([_valid(), _valid()], on_call=gate)
    deps = _deps(sessionmaker, llm, fake_clock)
    cmd = SubmitCommand(round_id=practice_round.id, term_ids=None, text="I gave up.")

    both = asyncio.gather(
        submit_attempt(deps, user_id=user.id, tz=BUSINESS_TZ, cmd=cmd),
        submit_attempt(deps, user_id=user.id, tz=BUSINESS_TZ, cmd=cmd),
    )
    gate.release.set()
    first, second = await both

    assert first.round_id == second.round_id == practice_round.id
    assert first.attempt.id != second.attempt.id
    async with sessionmaker() as db:
        count = await db.scalar(
            select(func.count())
            .select_from(PracticeAttempt)
            .where(PracticeAttempt.round_id == practice_round.id)
        )
    assert count == 2


async def test_korean_round_evaluates_with_the_korean_system_prompt(
    db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    term = await make_term(db_session, user, "먹다", language=Language.KO)
    await make_card(db_session, term, **_REVIEWED)
    llm = FakeLLMProvider([_valid()])
    deps = _deps(single_session_factory(db_session), llm, fake_clock)
    cmd = SubmitCommand(round_id=None, term_ids=[term.id], text="저는 밥을 먹었어요.")

    await submit_attempt(deps, user_id=user.id, tz=BUSINESS_TZ, cmd=cmd)

    assert "must be written in Hangul" in llm.calls[0].system
    assert llm.calls[0].user.startswith("Language: Korean\n")
    stored = await db_session.scalar(select(PracticeAttempt))
    assert stored is not None
    assert stored.prompt_version == "evaluate_sentence.v2.ko"
