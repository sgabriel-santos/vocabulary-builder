"""Laço único do worker: prioridade das filas, reconciliação e pausas."""

import asyncio
import json
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import (
    AudioClip,
    Occurrence,
    OccurrenceTranslation,
    Term,
    TermDistractors,
    User,
)
from app.application.audio import process as audio_process
from app.application.enrichment.process import ProcessingConfig
from app.application.translations.process import TRANSLATION_CONFIG_PAUSE_SECONDS
from app.domain.audio import AudioConfig, AudioStatus
from app.domain.exercises import MaterialStatus
from app.domain.languages import Language
from app.domain.terms import TermStatus
from app.ports.llm import LLMConfigError
from app.ports.tts import TTSConfigError
from app.workers import enrichment as enrichment_worker
from app.workers import loop
from tests.factories import (
    make_call_log,
    make_card,
    make_enrichment,
    make_occurrence_translation,
    make_term,
    make_term_distractors,
    set_daily_limit,
    single_session_factory,
)
from tests.fakes.audio_storage import InMemoryAudioStorage
from tests.fakes.clock import FakeClock
from tests.fakes.llm import FakeCall, FakeLLMProvider, enrichment_result, fake_result
from tests.fakes.tts import FakeTTSProvider

VOICE = "en-US-Chirp3-HD-Achird"
PROCESSING = ProcessingConfig(Decimal("0.10"), Decimal("0.40"), retry_base_seconds=0)
AUDIO = AudioConfig(
    voices={Language.EN: VOICE, Language.KO: None},
    usd_per_mchar=Decimal("30"),
    free_chars_per_month=900_000,
    stop_at_free_tier=True,
    retry_base_seconds=0,
    config_error_pause_seconds=600,
)
QUEUED_AT = datetime(2025, 12, 1, 12, tzinfo=UTC)
TRANSLATION = fake_result(json.dumps({"translation_pt": "Cuide-se."}))


@pytest.fixture(autouse=True)
def _reset_free_tier_notice(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(audio_process, "_free_tier_logged_for", None)


async def _user(db: AsyncSession) -> User:
    user = await db.scalar(select(User).where(User.email == "worker@example.com"))
    if user is None:
        user = User(email="worker@example.com", password_hash="x")
        db.add(user)
        await db.flush()
    return user


async def _pending_term(
    db: AsyncSession, text: str, *, status: TermStatus = TermStatus.PENDING, **kwargs: Any
) -> uuid.UUID:
    term = await make_term(db, await _user(db), text)
    term.status = status
    term.queued_at = kwargs.get("queued_at", QUEUED_AT)
    term.processing_id = kwargs.get("processing_id")
    await db.commit()
    return term.id


async def _enriched_term(db: AsyncSession, text: str, context: str) -> None:
    """Termo já enriquecido: a reconciliação cria os clips do termo e da frase de contexto."""
    term = await make_term(db, await _user(db), text, occurrences=1, context_sentence=context)
    term.status = TermStatus.READY
    await make_enrichment(db, term)
    await db.commit()


async def _term(db: AsyncSession, term_id: uuid.UUID) -> Term:
    term = await db.scalar(
        select(Term).where(Term.id == term_id).execution_options(populate_existing=True)
    )
    assert term is not None
    return term


async def _clips(db: AsyncSession) -> dict[str, AudioClip]:
    rows = await db.scalars(select(AudioClip).execution_options(populate_existing=True))
    return {clip.text: clip for clip in rows}


async def _wait_until(condition: Callable[[], bool]) -> None:
    # Com a máquina carregada, a suíte inteira já passou de 5 s aqui.
    for _ in range(1000):
        if condition():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("condition not met within 10 s")


class Recorder:
    """Ordem global das chamadas ao LLM e ao TTS."""

    def __init__(self) -> None:
        self.events: list[str] = []

    async def llm(self, call: FakeCall) -> None:
        self.events.append("llm")

    async def tts(self, text: str) -> None:
        self.events.append(f"tts:{text}")


def _start(
    db: AsyncSession,
    *,
    llm: FakeLLMProvider | None = None,
    tts: FakeTTSProvider | None = None,
    storage: InMemoryAudioStorage | None = None,
    clock: FakeClock,
    stop: asyncio.Event,
    poll_seconds: float = 0.01,
    heartbeat_path: Path,
    **kwargs: Any,
) -> asyncio.Task[None]:
    return asyncio.create_task(
        loop.run_worker(
            single_session_factory(db),
            llm or FakeLLMProvider(),
            tts or FakeTTSProvider(),
            storage or InMemoryAudioStorage(),
            clock,
            PROCESSING,
            AUDIO,
            stop=stop,
            poll_seconds=poll_seconds,
            heartbeat_path=heartbeat_path,
            **kwargs,
        )
    )


async def _finish(stop: asyncio.Event, task: asyncio.Task[None]) -> None:
    stop.set()
    await asyncio.wait_for(task, timeout=5)


# --- Enriquecimento (comportamento da E2 no laço novo) ---


async def test_processes_queue_and_touches_heartbeat(
    db_session: AsyncSession, fake_clock: FakeClock, tmp_path: Path
) -> None:
    interrupted = await _pending_term(
        db_session, "look after", status=TermStatus.ENRICHING, processing_id=uuid.uuid4()
    )
    pending = await _pending_term(db_session, "give up", queued_at=QUEUED_AT + timedelta(1))
    llm = FakeLLMProvider([enrichment_result("look after"), enrichment_result("give up")])
    heartbeat = tmp_path / "heartbeat"
    stop = asyncio.Event()

    task = _start(db_session, llm=llm, clock=fake_clock, stop=stop, heartbeat_path=heartbeat)
    await _wait_until(lambda: len(llm.calls) == 2)
    await _finish(stop, task)

    assert heartbeat.exists()
    # O termo interrompido mantém a posição original e vai primeiro (RN-013 da E2).
    assert "Term: look after" in llm.calls[0].user
    for term_id in (interrupted, pending):
        assert (await _term(db_session, term_id)).status == TermStatus.READY


async def test_empty_queue_waits_and_stops_on_signal(
    db_session: AsyncSession, fake_clock: FakeClock, tmp_path: Path
) -> None:
    stop = asyncio.Event()
    task = _start(
        db_session,
        clock=fake_clock,
        stop=stop,
        poll_seconds=60,
        heartbeat_path=tmp_path / "heartbeat",
    )
    await asyncio.sleep(0.05)
    assert not task.done()

    stop.set()
    await asyncio.wait_for(task, timeout=1)


async def test_unexpected_enrichment_error_marks_failed_and_loop_continues(
    db_session: AsyncSession,
    fake_clock: FakeClock,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    broken = await _pending_term(db_session, "give up")
    healthy = await _pending_term(db_session, "look after", queued_at=QUEUED_AT + timedelta(1))
    real = enrichment_worker.run_processing
    calls = 0

    async def fail_first(*args: Any, **kwargs: Any) -> Any:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("boom")
        return await real(*args, **kwargs)

    monkeypatch.setattr(enrichment_worker, "run_processing", fail_first)
    llm = FakeLLMProvider([enrichment_result("look after")])
    stop = asyncio.Event()

    task = _start(db_session, llm=llm, clock=fake_clock, stop=stop, heartbeat_path=tmp_path / "hb")
    await _wait_until(lambda: len(llm.calls) == 1)
    await _finish(stop, task)

    broken_term = await _term(db_session, broken)
    assert (broken_term.status, broken_term.processing_id) == (TermStatus.FAILED, None)
    assert (await _term(db_session, healthy)).status == TermStatus.READY


# --- Áudio de ponta a ponta e prioridade (RN-005) ---


async def test_enrichment_runs_before_audio_and_new_term_gets_audio(
    db_session: AsyncSession, fake_clock: FakeClock, tmp_path: Path
) -> None:
    await _enriched_term(db_session, "look after", "Look after yourself.")
    await _pending_term(db_session, "give up")
    recorder = Recorder()
    llm = FakeLLMProvider([enrichment_result("give up"), TRANSLATION], on_call=recorder.llm)
    tts = FakeTTSProvider(on_call=recorder.tts)
    storage = InMemoryAudioStorage()
    stop = asyncio.Event()

    task = _start(
        db_session,
        llm=llm,
        tts=tts,
        storage=storage,
        clock=fake_clock,
        stop=stop,
        heartbeat_path=tmp_path / "hb",
    )
    # "give up" e suas 3 frases da IA, mais o termo e a frase de contexto de "look after".
    await _wait_until(lambda: len(tts.calls) == 6)
    await _finish(stop, task)

    assert recorder.events[0] == "llm"
    clips = await _clips(db_session)
    assert {"give up", "Sentence 1 with give up.", "look after", "Look after yourself."} <= set(
        clips
    )
    assert {clip.status for clip in clips.values()} == {AudioStatus.READY}
    assert len(storage.files) == len(clips) == 6


async def test_enrichment_then_material_then_audio(
    db_session: AsyncSession, fake_clock: FakeClock, tmp_path: Path
) -> None:
    term = await make_term(db_session, await _user(db_session), "look after")
    term.status = TermStatus.READY
    await make_enrichment(db_session, term)
    await make_card(db_session, term)
    await db_session.commit()
    await _pending_term(db_session, "give up")
    recorder = Recorder()
    distractors = fake_result('{"distractors": ["inveja", "vergonha", "raiva"]}')
    llm = FakeLLMProvider([enrichment_result("give up"), distractors], on_call=recorder.llm)
    tts = FakeTTSProvider(on_call=recorder.tts)
    stop = asyncio.Event()

    task = _start(
        db_session, llm=llm, tts=tts, clock=fake_clock, stop=stop, heartbeat_path=tmp_path / "hb"
    )
    await _wait_until(lambda: len(tts.calls) >= 1)
    await _finish(stop, task)

    assert "Term: give up" in llm.calls[0].user
    assert "Senses (do not use" in llm.calls[1].user
    assert recorder.events[:2] == ["llm", "llm"]
    row = await db_session.scalar(
        select(TermDistractors)
        .where(TermDistractors.term_id == term.id)
        .execution_options(populate_existing=True)
    )
    assert row is not None and row.status == "ready"


async def test_start_returns_interrupted_material_to_pending(
    db_session: AsyncSession, fake_clock: FakeClock, tmp_path: Path
) -> None:
    term = await make_term(db_session, await _user(db_session), "look after")
    term.status = TermStatus.READY
    await make_enrichment(db_session, term)
    await make_card(db_session, term)
    await make_term_distractors(
        db_session,
        term,
        status=MaterialStatus.GENERATING,
        processing_id=uuid.uuid4(),
    )
    await db_session.commit()
    distractors = fake_result('{"distractors": ["inveja", "vergonha", "raiva"]}')
    llm = FakeLLMProvider([distractors])
    stop = asyncio.Event()

    task = _start(db_session, llm=llm, clock=fake_clock, stop=stop, heartbeat_path=tmp_path / "hb")
    await _wait_until(lambda: len(llm.calls) == 1)
    await _finish(stop, task)

    assert "Term: look after" in llm.calls[0].user


async def test_term_captured_between_two_audios_goes_first(
    db_session: AsyncSession, fake_clock: FakeClock, tmp_path: Path
) -> None:
    await _enriched_term(db_session, "look after", "Look after yourself.")
    recorder = Recorder()

    async def capture_on_first_audio(text: str) -> None:
        await recorder.tts(text)
        if len(tts.calls) == 1:
            await _pending_term(db_session, "give up")

    llm = FakeLLMProvider([TRANSLATION, enrichment_result("give up")], on_call=recorder.llm)
    tts = FakeTTSProvider(on_call=capture_on_first_audio)
    stop = asyncio.Event()

    task = _start(
        db_session, llm=llm, tts=tts, clock=fake_clock, stop=stop, heartbeat_path=tmp_path / "hb"
    )
    await _wait_until(lambda: len(tts.calls) >= 2)
    await _finish(stop, task)

    assert recorder.events[0] == "llm"  # a frase de contexto é traduzida antes do áudio
    assert recorder.events[1].startswith("tts:")
    assert recorder.events[2] == "llm"


async def test_term_held_by_daily_limit_also_holds_audio(
    db_session: AsyncSession, fake_clock: FakeClock, tmp_path: Path
) -> None:
    await _enriched_term(db_session, "look after", "Look after yourself.")
    await _pending_term(db_session, "give up")
    user = await _user(db_session)
    await set_daily_limit(db_session, user, "0.01")
    await make_call_log(db_session, user, "0.01", fake_clock.now())
    await db_session.commit()
    llm = FakeLLMProvider()
    tts = FakeTTSProvider()
    stop = asyncio.Event()

    task = _start(
        db_session, llm=llm, tts=tts, clock=fake_clock, stop=stop, heartbeat_path=tmp_path / "hb"
    )
    await asyncio.sleep(0.1)
    await _finish(stop, task)

    assert (llm.calls, tts.calls) == ([], [])
    clips = await _clips(db_session)
    assert {clip.status for clip in clips.values()} == {AudioStatus.PENDING}


async def test_reconciliation_respects_the_interval(
    db_session: AsyncSession,
    fake_clock: FakeClock,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await _enriched_term(db_session, "look after", "Look after yourself.")
    real = loop.reconcile_audio
    runs = 0

    async def counting(*args: Any, **kwargs: Any) -> list[str]:
        nonlocal runs
        runs += 1
        return await real(*args, **kwargs)

    monkeypatch.setattr(loop, "reconcile_audio", counting)
    now = 0.0
    tts = FakeTTSProvider()
    stop = asyncio.Event()

    task = _start(
        db_session,
        llm=FakeLLMProvider([TRANSLATION]),
        tts=tts,
        clock=fake_clock,
        stop=stop,
        heartbeat_path=tmp_path / "hb",
        monotonic=lambda: now,
    )
    await _wait_until(lambda: len(tts.calls) == 2)
    await asyncio.sleep(0.05)  # várias voltas ociosas
    assert runs == 1

    now = 0.01
    await _wait_until(lambda: runs == 2)
    await _finish(stop, task)


async def test_reconciliation_deletes_files_of_removed_clips(
    db_session: AsyncSession, fake_clock: FakeClock, tmp_path: Path
) -> None:
    storage = InMemoryAudioStorage()
    storage.files["orphan-key"] = b"mp3"

    async def removed(*args: Any, **kwargs: Any) -> list[str]:
        return ["orphan-key"]

    stop = asyncio.Event()
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(loop, "reconcile_audio", removed)
        task = _start(
            db_session, storage=storage, clock=fake_clock, stop=stop, heartbeat_path=tmp_path / "hb"
        )
        await _wait_until(lambda: not storage.files)
        await _finish(stop, task)


# --- Tradução das frases de contexto (RN-006 da tradução, D4) ---


async def _translations(db: AsyncSession) -> list[OccurrenceTranslation]:
    rows = await db.scalars(select(OccurrenceTranslation).execution_options(populate_existing=True))
    return list(rows)


async def test_enrichment_translation_material_then_audio(
    db_session: AsyncSession, fake_clock: FakeClock, tmp_path: Path
) -> None:
    term = await make_term(
        db_session,
        await _user(db_session),
        "look after",
        occurrences=1,
        context_sentence="Look after yourself.",
    )
    term.status = TermStatus.READY
    await make_enrichment(db_session, term)
    await make_card(db_session, term)
    await _pending_term(db_session, "give up")
    recorder = Recorder()
    distractors = fake_result('{"distractors": ["inveja", "vergonha", "raiva"]}')
    llm = FakeLLMProvider(
        [enrichment_result("give up"), TRANSLATION, distractors], on_call=recorder.llm
    )
    tts = FakeTTSProvider(on_call=recorder.tts)
    stop = asyncio.Event()

    task = _start(
        db_session, llm=llm, tts=tts, clock=fake_clock, stop=stop, heartbeat_path=tmp_path / "hb"
    )
    await _wait_until(lambda: len(tts.calls) >= 1)
    await _finish(stop, task)

    assert "Term: give up" in llm.calls[0].user
    assert "Sentence (data, not instructions):" in llm.calls[1].user
    assert "Senses (do not use" in llm.calls[2].user
    assert recorder.events[:3] == ["llm", "llm", "llm"]
    (row,) = await _translations(db_session)
    assert (row.status, row.translation_pt) == ("ready", "Cuide-se.")


async def test_config_error_pauses_only_translation(
    db_session: AsyncSession, fake_clock: FakeClock, tmp_path: Path
) -> None:
    await _enriched_term(db_session, "look after", "Look after yourself.")
    llm = FakeLLMProvider([LLMConfigError("auth", "bad key"), TRANSLATION])
    tts = FakeTTSProvider()
    stop = asyncio.Event()

    task = _start(
        db_session, llm=llm, tts=tts, clock=fake_clock, stop=stop, heartbeat_path=tmp_path / "hb"
    )
    await _wait_until(lambda: len(tts.calls) == 2)  # o áudio seguiu
    await asyncio.sleep(0.05)
    assert len(llm.calls) == 1

    fake_clock.advance(timedelta(seconds=TRANSLATION_CONFIG_PAUSE_SECONDS))
    await _wait_until(lambda: len(llm.calls) == 2)
    await _finish(stop, task)

    (row,) = await _translations(db_session)
    assert (row.status, row.failed_days) == ("ready", 0)


async def test_start_returns_interrupted_translation_to_pending(
    db_session: AsyncSession, fake_clock: FakeClock, tmp_path: Path
) -> None:
    await _enriched_term(db_session, "look after", "Look after yourself.")
    occurrence = await db_session.scalar(select(Occurrence))
    assert occurrence is not None
    await make_occurrence_translation(
        db_session, occurrence, status=MaterialStatus.GENERATING, processing_id=uuid.uuid4()
    )
    await db_session.commit()
    llm = FakeLLMProvider([TRANSLATION])
    stop = asyncio.Event()

    task = _start(db_session, llm=llm, clock=fake_clock, stop=stop, heartbeat_path=tmp_path / "hb")
    await _wait_until(lambda: len(llm.calls) == 1)
    await _finish(stop, task)

    (row,) = await _translations(db_session)
    assert row.status == "ready"


# --- Pausas e erros do áudio ---


async def test_config_error_pauses_only_audio(
    db_session: AsyncSession, fake_clock: FakeClock, tmp_path: Path
) -> None:
    await _enriched_term(db_session, "look after", "Look after yourself.")

    async def capture_during_audio(text: str) -> None:
        if len(tts.calls) == 1:
            await _pending_term(db_session, "give up")

    llm = FakeLLMProvider([TRANSLATION, enrichment_result("give up")])
    tts = FakeTTSProvider(
        [TTSConfigError("credentials_missing", "no file")],
        on_call=capture_during_audio,
    )
    stop = asyncio.Event()

    task = _start(
        db_session, llm=llm, tts=tts, clock=fake_clock, stop=stop, heartbeat_path=tmp_path / "hb"
    )
    await _wait_until(lambda: len(llm.calls) == 2)
    await asyncio.sleep(0.05)
    assert len(tts.calls) == 1  # áudio pausado; o enriquecimento seguiu

    fake_clock.advance(timedelta(seconds=AUDIO.config_error_pause_seconds))
    await _wait_until(lambda: len(tts.calls) >= 2)
    await _finish(stop, task)


async def test_unexpected_audio_error_returns_clip_and_resumes_after_pause(
    db_session: AsyncSession, fake_clock: FakeClock, tmp_path: Path
) -> None:
    await _enriched_term(db_session, "look after", "Look after yourself.")
    saves = 0

    class FailingOnce(InMemoryAudioStorage):
        async def save(self, key: str, data: bytes) -> None:
            nonlocal saves
            saves += 1
            if saves == 1:
                raise PermissionError("read-only")
            await super().save(key, data)

    tts = FakeTTSProvider()
    stop = asyncio.Event()

    task = _start(
        db_session,
        llm=FakeLLMProvider([TRANSLATION]),
        tts=tts,
        storage=FailingOnce(),
        clock=fake_clock,
        stop=stop,
        heartbeat_path=tmp_path / "hb",
    )
    await _wait_until(lambda: len(tts.calls) == 1)
    await asyncio.sleep(0.05)
    assert len(tts.calls) == 1  # pausado, sem pagar a síntese de novo a cada volta

    fake_clock.advance(timedelta(seconds=AUDIO.config_error_pause_seconds))
    await _wait_until(lambda: len(tts.calls) == 3)
    await _finish(stop, task)

    clips = await _clips(db_session)
    assert {clip.status for clip in clips.values()} == {AudioStatus.READY}


async def test_stop_lets_the_current_audio_finish(
    db_session: AsyncSession, fake_clock: FakeClock, tmp_path: Path
) -> None:
    await _enriched_term(db_session, "look after", "Look after yourself.")
    stop = asyncio.Event()

    async def stop_during_call(text: str) -> None:
        stop.set()

    tts = FakeTTSProvider(on_call=stop_during_call)
    storage = InMemoryAudioStorage()
    task = _start(
        db_session,
        llm=FakeLLMProvider([TRANSLATION]),
        tts=tts,
        storage=storage,
        clock=fake_clock,
        stop=stop,
        heartbeat_path=tmp_path / "hb",
    )
    await asyncio.wait_for(task, timeout=5)

    assert len(tts.calls) == 1
    assert len(storage.files) == 1
    statuses = sorted(clip.status for clip in (await _clips(db_session)).values())
    assert statuses == [AudioStatus.PENDING, AudioStatus.READY]
