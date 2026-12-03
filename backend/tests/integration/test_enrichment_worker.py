"""Worker de enriquecimento (RF-001, RN-013, RN-014, recuperação após queda)."""

import asyncio
import uuid
from collections.abc import AsyncGenerator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import ProviderCallLog, Term, User, UserSettings
from app.application.enrichment.process import ProcessingConfig
from app.domain.terms import TermStatus
from app.workers import enrichment as worker
from app.workers.enrichment import process_next, reset_interrupted, run_worker
from tests.factories import make_term
from tests.fakes.clock import FakeClock
from tests.fakes.llm import FakeLLMProvider, enrichment_result

CONFIG = ProcessingConfig(Decimal("0.10"), Decimal("0.40"), retry_base_seconds=0)
QUEUED_AT = datetime(2025, 12, 1, 12, tzinfo=UTC)


def _factory(db: AsyncSession) -> Callable[[], AbstractAsyncContextManager[AsyncSession]]:
    """Fábrica que entrega sempre a sessão do teste (transação desfeita no fim)."""

    @asynccontextmanager
    async def session() -> AsyncGenerator[AsyncSession]:
        yield db

    return session


async def _term(
    db: AsyncSession, text: str, *, status: TermStatus = TermStatus.PENDING, **kwargs: Any
) -> uuid.UUID:
    user = await db.scalar(select(User).where(User.email == "worker@example.com"))
    if user is None:
        user = User(email="worker@example.com", password_hash="x")
        db.add(user)
        await db.flush()
    term = await make_term(db, user, text)
    term.status = status
    term.queued_at = kwargs.get("queued_at", QUEUED_AT)
    term.processing_id = kwargs.get("processing_id")
    await db.commit()
    return term.id


async def _status(db: AsyncSession, term_id: uuid.UUID) -> Term:
    term = await db.scalar(
        select(Term).where(Term.id == term_id).execution_options(populate_existing=True)
    )
    assert term is not None
    return term


async def _wait_until(condition: Callable[[], bool]) -> None:
    for _ in range(500):
        if condition():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("condition not met within 5 s")


async def test_reset_returns_interrupted_terms_to_their_queue_position(
    db_session: AsyncSession,
) -> None:
    term_id = await _term(
        db_session, "give up", status=TermStatus.ENRICHING, processing_id=uuid.uuid4()
    )

    assert await reset_interrupted(db_session) == 1

    term = await _status(db_session, term_id)
    assert (term.status, term.queued_at, term.processing_id) == (
        TermStatus.PENDING,
        QUEUED_AT,
        None,
    )


async def test_process_next_handles_one_term(
    db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    term_id = await _term(db_session, "give up")
    llm = FakeLLMProvider([enrichment_result()])

    assert await process_next(_factory(db_session), llm, fake_clock, CONFIG) is True
    assert await process_next(_factory(db_session), llm, fake_clock, CONFIG) is False
    assert (await _status(db_session, term_id)).status == TermStatus.READY


async def test_run_worker_processes_queue_and_touches_heartbeat(
    db_session: AsyncSession, fake_clock: FakeClock, tmp_path: Path
) -> None:
    interrupted = await _term(
        db_session, "look after", status=TermStatus.ENRICHING, processing_id=uuid.uuid4()
    )
    pending = await _term(db_session, "give up", queued_at=QUEUED_AT + timedelta(1))
    llm = FakeLLMProvider([enrichment_result("look after"), enrichment_result("give up")])
    heartbeat = tmp_path / "heartbeat"
    stop = asyncio.Event()

    task = asyncio.create_task(
        run_worker(
            _factory(db_session),
            llm,
            fake_clock,
            CONFIG,
            stop=stop,
            poll_seconds=0.01,
            heartbeat_path=heartbeat,
        )
    )
    await _wait_until(lambda: len(llm.calls) == 2)
    stop.set()
    await asyncio.wait_for(task, timeout=5)

    assert heartbeat.exists()
    # O termo interrompido mantém a posição original e vai primeiro (RN-013).
    assert "Term: look after" in llm.calls[0].user
    for term_id in (interrupted, pending):
        assert (await _status(db_session, term_id)).status == TermStatus.READY


async def test_empty_queue_waits_and_stops_on_signal(
    db_session: AsyncSession, fake_clock: FakeClock, tmp_path: Path
) -> None:
    stop = asyncio.Event()
    task = asyncio.create_task(
        run_worker(
            _factory(db_session),
            FakeLLMProvider(),
            fake_clock,
            CONFIG,
            stop=stop,
            poll_seconds=60,
            heartbeat_path=tmp_path / "heartbeat",
        )
    )
    await asyncio.sleep(0.05)
    assert not task.done()

    stop.set()
    await asyncio.wait_for(task, timeout=1)


async def test_unexpected_error_marks_failed_and_loop_continues(
    db_session: AsyncSession,
    fake_clock: FakeClock,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    broken = await _term(db_session, "give up")
    healthy = await _term(db_session, "look after", queued_at=QUEUED_AT + timedelta(1))
    real = worker.run_processing
    calls = 0

    async def fail_first(*args: Any, **kwargs: Any) -> Any:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("boom")
        return await real(*args, **kwargs)

    monkeypatch.setattr(worker, "run_processing", fail_first)
    llm = FakeLLMProvider([enrichment_result("look after")])
    stop = asyncio.Event()

    task = asyncio.create_task(
        run_worker(
            _factory(db_session),
            llm,
            fake_clock,
            CONFIG,
            stop=stop,
            poll_seconds=0.01,
            heartbeat_path=tmp_path / "heartbeat",
        )
    )
    await _wait_until(lambda: len(llm.calls) == 1)
    stop.set()
    await asyncio.wait_for(task, timeout=5)

    broken_term = await _status(db_session, broken)
    assert (broken_term.status, broken_term.processing_id) == (TermStatus.FAILED, None)
    assert (await _status(db_session, healthy)).status == TermStatus.READY


async def test_next_day_releases_terms_held_by_the_daily_limit(
    db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    term_id = await _term(db_session, "give up")
    user_id = (await _status(db_session, term_id)).user_id
    db_session.add(UserSettings(user_id=user_id, daily_cost_limit_usd=Decimal("0.01")))
    db_session.add(
        ProviderCallLog(
            user_id=user_id,
            processing_id=uuid.uuid4(),
            provider="fake",
            model="fake-model",
            operation="enrich_term",
            latency_ms=800,
            estimated_cost_usd=Decimal("0.01"),
            success=True,
            created_at=fake_clock.now(),
        )
    )
    await db_session.commit()
    llm = FakeLLMProvider([enrichment_result()])

    assert await process_next(_factory(db_session), llm, fake_clock, CONFIG) is False

    fake_clock.advance(timedelta(days=1))

    assert await process_next(_factory(db_session), llm, fake_clock, CONFIG) is True
    assert (await _status(db_session, term_id)).status == TermStatus.READY
