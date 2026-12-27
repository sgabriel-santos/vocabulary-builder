"""`_main` do worker: a tarefa dos lembretes em volta do laço das filas (RN-016)."""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from pydantic import SecretStr

from app.adapters.push.web_push import generate_vapid_keys
from app.core.config import Settings
from app.workers import __main__ as worker_main
from app.workers import reminders


class _Worker:
    """Troca o banco, os provedores e o laço das filas; registra a ordem dos eventos."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.events: list[str] = []
        self.sending = asyncio.Event()
        self.queues: Callable[[], Awaitable[None]] = self._return
        worker = self

        class _Engine:
            async def dispose(self) -> None:
                worker.events.append("disposed")

        class _Dispatcher:
            def __init__(self, *_: Any) -> None:
                pass

            async def tick(self) -> None:
                worker.sending.set()
                await asyncio.sleep(0.05)
                worker.events.append("sent")

        async def _run_worker(*_: Any, **__: Any) -> None:
            worker.events.append("queues")
            await worker.queues()

        # sem isto o teste deixaria handlers de SIGINT/SIGTERM no loop do pytest
        monkeypatch.setattr(asyncio.get_running_loop(), "add_signal_handler", lambda *_: None)
        monkeypatch.setattr(worker_main, "build_engine", lambda _: _Engine())
        monkeypatch.setattr(worker_main, "build_sessionmaker", lambda _: None)
        for name in ("get_llm_provider", "get_tts_provider", "get_audio_storage"):
            monkeypatch.setattr(worker_main, name, lambda _: None)
        monkeypatch.setattr(worker_main, "run_worker", _run_worker)
        monkeypatch.setattr(reminders, "ReminderDispatcher", _Dispatcher)

    async def _return(self) -> None:
        return None


def _settings(private: str | None, public: str | None) -> Settings:
    return Settings(
        app_env="test",
        vapid_private_key=None if private is None else SecretStr(private),
        vapid_public_key=public,
    )


@pytest.mark.parametrize(
    ("private", "public"),
    [(None, None), (generate_vapid_keys()[0], generate_vapid_keys()[1])],
    ids=["missing", "mismatch"],
)
async def test_queues_run_without_a_valid_pair(
    private: str | None, public: str | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    worker = _Worker(monkeypatch)

    async with asyncio.timeout(5):
        await worker_main._main(_settings(private, public))

    assert worker.events == ["queues", "disposed"]


@pytest.mark.parametrize("queues_fail", [False, True], ids=["stopped", "queues-crash"])
async def test_send_in_progress_finishes_before_the_database_closes(
    queues_fail: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    worker = _Worker(monkeypatch)

    async def _while_sending() -> None:
        await worker.sending.wait()
        if queues_fail:
            raise RuntimeError("queues down")

    worker.queues = _while_sending

    async with asyncio.timeout(5):
        if queues_fail:
            with pytest.raises(RuntimeError, match="queues down"):
                await worker_main._main(_settings(*generate_vapid_keys()))
        else:
            await worker_main._main(_settings(*generate_vapid_keys()))

    assert worker.events == ["queues", "sent", "disposed"]
