"""Tarefa dos lembretes no worker (RN-016, critério 7): independente das filas de IA."""

import asyncio
from collections.abc import AsyncIterator
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
import pytest_asyncio
from pydantic import SecretStr
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker
from structlog.testing import capture_logs

from app.adapters.db.models import User
from app.adapters.push.web_push import generate_vapid_keys
from app.application.enrichment.process import ProcessingConfig
from app.application.reminders.dispatch import ReminderDispatcher
from app.core.config import Settings
from app.domain.audio import AudioConfig
from app.domain.enrichment import BUSINESS_TZ
from app.domain.languages import Language
from app.domain.terms import TermStatus
from app.workers import loop
from app.workers.reminders import run_reminders, start_reminders
from tests.factories import (
    make_push_device,
    make_reminder_preferences,
    make_term,
    make_user_language,
    make_user_session,
)
from tests.fakes.audio_storage import InMemoryAudioStorage
from tests.fakes.clock import FakeClock
from tests.fakes.llm import FakeCall, FakeLLMProvider, enrichment_result
from tests.fakes.push import FakePushSender
from tests.fakes.tts import FakeTTSProvider

NOW = datetime(2026, 1, 15, 19, tzinfo=BUSINESS_TZ)
YESTERDAY = NOW - timedelta(days=1)


@pytest_asyncio.fixture
async def sessionmaker_(engine: AsyncEngine) -> AsyncIterator[async_sessionmaker]:  # type: ignore[type-arg]
    """Sessões reais: as duas tarefas rodam ao mesmo tempo."""
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    async with sessions() as db:
        user = User(email="reminder-worker@example.com", password_hash="x")
        db.add(user)
        await db.flush()
        await make_user_language(db, user)
        await make_push_device(db, await make_user_session(db, user))
        await make_reminder_preferences(
            db, user, activated_at=YESTERDAY, schedule_updated_at=YESTERDAY
        )
        term = await make_term(db, user, "give up", created_at=YESTERDAY)
        term.status = TermStatus.PENDING
        term.queued_at = YESTERDAY
        await db.commit()
    try:
        yield sessions
    finally:
        async with sessions() as db:
            await db.execute(delete(User).where(User.id == user.id))
            await db.commit()


async def test_notice_leaves_on_time_while_the_llm_is_stuck(
    sessionmaker_: async_sessionmaker,  # type: ignore[type-arg]
    tmp_path: Path,
) -> None:
    clock = FakeClock(NOW)
    stop = asyncio.Event()
    stuck = asyncio.Event()
    release = asyncio.Event()
    sent = asyncio.Event()

    async def _hold(_: FakeCall) -> None:
        stuck.set()
        await release.wait()

    async def _sent() -> None:
        sent.set()

    llm = FakeLLMProvider([enrichment_result()], on_call=_hold)
    sender = FakePushSender(on_call=_sent)
    queues = asyncio.create_task(
        loop.run_worker(
            sessionmaker_,
            llm,
            FakeTTSProvider(),
            InMemoryAudioStorage(),
            clock,
            ProcessingConfig(Decimal("0.10"), Decimal("0.40"), retry_base_seconds=0),
            AudioConfig(
                voices={Language.EN: None, Language.KO: None},
                usd_per_mchar=Decimal("30"),
                free_chars_per_month=900_000,
                stop_at_free_tier=True,
                retry_base_seconds=0,
                config_error_pause_seconds=600,
            ),
            stop=stop,
            poll_seconds=0.01,
            heartbeat_path=tmp_path / "heartbeat",
        )
    )
    async with asyncio.timeout(10):
        await stuck.wait()
        reminders = asyncio.create_task(
            run_reminders(ReminderDispatcher(sessionmaker_, sender, clock), stop=stop)
        )
        await sent.wait()
        assert not release.is_set()
        stop.set()
        release.set()
        await asyncio.gather(queues, reminders)

    assert len(sender.sent) == 1


class _ScriptedDispatcher(ReminderDispatcher):
    def __init__(self) -> None:
        self.ticks = 0
        self.started = asyncio.Event()
        self.release = asyncio.Event()
        self.finished = False

    async def tick(self) -> None:
        self.ticks += 1
        if self.ticks == 1:
            raise RuntimeError("database down")
        self.started.set()
        await self.release.wait()
        self.finished = True


async def test_failed_tick_does_not_end_the_task_and_stop_waits_the_send() -> None:
    dispatcher = _ScriptedDispatcher()
    stop = asyncio.Event()

    with capture_logs() as logs:
        task = asyncio.create_task(run_reminders(dispatcher, stop=stop, tick_seconds=0.01))
        async with asyncio.timeout(5):
            await dispatcher.started.wait()
            stop.set()
            await asyncio.sleep(0.05)
            assert not task.done()
            dispatcher.release.set()
            await task

    assert dispatcher.finished
    assert any(log["event"] == "reminder_iteration_failed" for log in logs)


def _settings(private: str | None, public: str | None) -> Settings:
    return Settings(
        app_env="test",
        vapid_private_key=None if private is None else SecretStr(private),
        vapid_public_key=public,
    )


@pytest.mark.parametrize(
    ("private", "public", "event"),
    [
        (None, None, "vapid_keys_missing"),
        (generate_vapid_keys()[0], None, "vapid_keys_missing"),
        (None, generate_vapid_keys()[1], "vapid_keys_missing"),
        (generate_vapid_keys()[0], generate_vapid_keys()[1], "vapid_keys_mismatch"),
    ],
    ids=["none", "only-private", "only-public", "mismatch"],
)
async def test_task_does_not_start_without_a_valid_pair(
    private: str | None,
    public: str | None,
    event: str,
    sessionmaker_: async_sessionmaker,  # type: ignore[type-arg]
) -> None:
    with capture_logs() as logs:
        task = start_reminders(_settings(private, public), sessionmaker_, stop=asyncio.Event())

    assert task is None
    assert [log["event"] for log in logs] == [event]


async def test_task_starts_with_a_matching_pair(
    sessionmaker_: async_sessionmaker,  # type: ignore[type-arg]
) -> None:
    stop = asyncio.Event()
    stop.set()

    task = start_reminders(_settings(*generate_vapid_keys()), sessionmaker_, stop=stop)

    assert task is not None
    await task
