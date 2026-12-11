"""Reserva, geração, custo e trava mensal do áudio (RN-004 a RN-008)."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
import structlog
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from structlog.testing import capture_logs

from app.adapters.db.models import AudioClip, ProviderCallLog, User
from app.application.audio import process
from app.application.audio.process import (
    ClaimedAudio,
    SynthesisOutcome,
    claim_next_audio,
    process_next_audio,
    reset_interrupted_audio,
    run_synthesis,
)
from app.application.enrichment.budget import avg_cost_per_term
from app.domain.audio import AudioConfig, AudioStatus, storage_key
from app.domain.enrichment import ProcessingOutcome
from app.domain.languages import Language
from app.ports.tts import TTSConfigError, TTSTransientError
from tests.factories import (
    make_audio_clip,
    make_call_log,
    make_tts_log,
    set_daily_limit,
    single_session_factory,
)
from tests.fakes.audio_storage import InMemoryAudioStorage
from tests.fakes.clock import FakeClock
from tests.fakes.tts import FakeTTSProvider

VOICE = "en-US-Chirp3-HD-Achird"
NOW = datetime(2026, 12, 15, 15, tzinfo=UTC)
CONFIG = AudioConfig(
    voices={Language.EN: VOICE, Language.KO: None},
    usd_per_mchar=Decimal("30"),
    free_chars_per_month=900_000,
    stop_at_free_tier=True,
    retry_base_seconds=0,
    config_error_pause_seconds=600,
)
NO_STOP = AudioConfig(**{**CONFIG.__dict__, "stop_at_free_tier": False})


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock(NOW)


@pytest.fixture(autouse=True)
def _reset_free_tier_notice(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(process, "_free_tier_logged_for", None)


async def _user(db: AsyncSession, email: str = "audio@example.com") -> User:
    user = User(email=email, password_hash="x")
    db.add(user)
    await db.flush()
    return user


async def _clip(db: AsyncSession, user: User, text: str, **kwargs: Any) -> AudioClip:
    clip = await make_audio_clip(db, user, text, voice=VOICE, **kwargs)
    await db.commit()
    return clip


async def _reload(db: AsyncSession, clip_id: uuid.UUID) -> AudioClip:
    clip = await db.scalar(
        select(AudioClip).where(AudioClip.id == clip_id).execution_options(populate_existing=True)
    )
    assert clip is not None
    return clip


async def _logs(db: AsyncSession) -> list[ProviderCallLog]:
    rows = await db.scalars(
        select(ProviderCallLog)
        .where(ProviderCallLog.operation == "synthesize_speech", ProviderCallLog.model == VOICE)
        .order_by(ProviderCallLog.created_at, ProviderCallLog.id)
    )
    return list(rows)


async def _claim(db: AsyncSession, config: AudioConfig = CONFIG) -> ClaimedAudio:
    claimed = await claim_next_audio(db, NOW, config)
    assert claimed is not None
    return claimed


async def _synthesize(
    db: AsyncSession,
    clock: FakeClock,
    tts: FakeTTSProvider | None = None,
    storage: InMemoryAudioStorage | None = None,
    config: AudioConfig = CONFIG,
) -> tuple[ClaimedAudio, SynthesisOutcome]:
    claimed = await _claim(db, config)
    outcome = await run_synthesis(
        db,
        claimed,
        tts or FakeTTSProvider(),
        storage or InMemoryAudioStorage(),
        clock,
        config,
    )
    return claimed, outcome


async def test_synthesis_uses_the_voice_of_the_clip(
    db_session: AsyncSession, clock: FakeClock
) -> None:
    korean_voice = "ko-KR-Chirp3-HD-Achernar"
    config = AudioConfig(
        **{**CONFIG.__dict__, "voices": {Language.EN: VOICE, Language.KO: korean_voice}}
    )
    user = await _user(db_session)
    await make_audio_clip(db_session, user, "사과", voice=korean_voice)
    await db_session.commit()
    tts = FakeTTSProvider()

    await _synthesize(db_session, clock, tts=tts, config=config)

    assert tts.voices == [korean_voice]
    log = await db_session.scalar(
        select(ProviderCallLog).where(ProviderCallLog.operation == "synthesize_speech")
    )
    assert log is not None
    assert log.model == korean_voice


# --- Reserva ---


async def test_claim_follows_queue_order(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    await _clip(db_session, user, "Never give up.", queued_at=NOW - timedelta(minutes=1))
    first = await _clip(db_session, user, "give up", queued_at=NOW - timedelta(minutes=5))

    claimed = await _claim(db_session)

    assert (claimed.clip_id, claimed.text, claimed.attempts) == (first.id, "give up", 0)
    clip = await _reload(db_session, first.id)
    assert (clip.status, clip.processing_id) == (AudioStatus.GENERATING, claimed.processing_id)


async def test_claim_skips_clips_not_pending(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    for status in (AudioStatus.GENERATING, AudioStatus.READY, AudioStatus.FAILED):
        await _clip(db_session, user, f"text {status}", status=status)

    assert await claim_next_audio(db_session, NOW, CONFIG) is None


@pytest.mark.parametrize(
    ("limit", "enrichment_cost", "audio_cost"),
    [("0.01", "0.005", "0.005"), ("0.01", "0.01", "0"), ("0", "0", "0")],
    ids=["enrichment-plus-audio", "enrichment-only", "zero-limit"],
)
async def test_daily_limit_holds_audio(
    db_session: AsyncSession, limit: str, enrichment_cost: str, audio_cost: str
) -> None:
    user = await _user(db_session)
    await set_daily_limit(db_session, user, limit)
    await make_call_log(db_session, user, enrichment_cost, NOW)
    await make_tts_log(db_session, user, 50, NOW, cost=audio_cost)
    await _clip(db_session, user, "give up")

    assert await claim_next_audio(db_session, NOW, CONFIG) is None


async def test_daily_limit_of_one_user_does_not_hold_another(db_session: AsyncSession) -> None:
    blocked = await _user(db_session)
    other = await _user(db_session, "other@example.com")
    await set_daily_limit(db_session, blocked, "0")
    await _clip(db_session, blocked, "give up", queued_at=NOW - timedelta(minutes=5))
    free = await _clip(db_session, other, "look after")

    assert (await _claim(db_session)).clip_id == free.id


async def test_free_tier_lock_holds_audio_until_next_month(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Logger novo: o do módulo pode já estar em cache (structlog) por um teste anterior,
    # e aí o `capture_logs` não o enxergaria.
    monkeypatch.setattr(process, "logger", structlog.get_logger(process.__name__))
    user = await _user(db_session)
    await make_tts_log(db_session, user, 600_000, datetime(2026, 12, 1, 3, tzinfo=UTC))
    await make_tts_log(db_session, user, 300_000, NOW - timedelta(hours=1))
    # Fora da soma: mês anterior (00:00 de 1º/12 em Brasília = 03:00 UTC) e chamada que falhou.
    await make_tts_log(db_session, user, 500_000, datetime(2026, 12, 1, 2, 59, tzinfo=UTC))
    await make_tts_log(db_session, user, 50, NOW, success=False)
    await _clip(db_session, user, "give up")

    with capture_logs() as logs:
        assert await claim_next_audio(db_session, NOW, CONFIG) is None
        assert await claim_next_audio(db_session, NOW, CONFIG) is None
    assert [e["event"] for e in logs].count("audio_free_tier_reached") == 1

    next_month = datetime(2027, 1, 1, 3, tzinfo=UTC)
    assert await claim_next_audio(db_session, next_month, CONFIG) is not None


async def test_free_tier_lock_can_be_disabled(db_session: AsyncSession, clock: FakeClock) -> None:
    user = await _user(db_session)
    await make_tts_log(db_session, user, 900_000, NOW - timedelta(hours=1))
    await _clip(db_session, user, "give up")

    _, outcome = await _synthesize(db_session, clock, config=NO_STOP)

    assert outcome == SynthesisOutcome.READY
    # 7 caracteres acima da franquia, a US$ 30 por milhão.
    assert (await _logs(db_session))[-1].estimated_cost_usd == Decimal("0.00021000")


# --- Geração ---


async def test_success_stores_file_and_logs_free_call(
    db_session: AsyncSession, clock: FakeClock
) -> None:
    user = await _user(db_session)
    clip = await _clip(db_session, user, "Never give up.")
    storage = InMemoryAudioStorage()

    claimed, outcome = await _synthesize(db_session, clock, storage=storage)

    assert outcome == SynthesisOutcome.READY
    key = storage_key(user.id, clip.id)
    assert storage.files[key] == b"mp3:Never give up."
    ready = await _reload(db_session, clip.id)
    assert (ready.status, ready.ready_at, ready.size_bytes, ready.mime_type) == (
        AudioStatus.READY,
        NOW,
        len(b"mp3:Never give up."),
        "audio/mpeg",
    )
    assert (ready.processing_id, ready.last_error_code) == (None, None)
    [log] = await _logs(db_session)
    assert (log.user_id, log.term_id, log.processing_id) == (user.id, None, claimed.processing_id)
    assert (log.provider, log.model, log.input_characters) == ("fake", VOICE, 14)
    assert (log.success, log.estimated_cost_usd, log.processing_outcome) == (
        True,
        Decimal(0),
        None,
    )


async def test_call_crossing_the_free_tier_pays_only_the_excess(
    db_session: AsyncSession, clock: FakeClock
) -> None:
    user = await _user(db_session)
    await make_tts_log(db_session, user, 899_990, NOW - timedelta(hours=1))
    await _clip(db_session, user, "x" * 20)

    await _synthesize(db_session, clock)

    # 10 dos 20 caracteres passam da franquia.
    assert (await _logs(db_session))[-1].estimated_cost_usd == Decimal("0.00030000")


async def test_transient_failures_then_success(db_session: AsyncSession, clock: FakeClock) -> None:
    user = await _user(db_session)
    clip = await _clip(db_session, user, "give up")
    tts = FakeTTSProvider(
        [TTSTransientError("unavailable", "503"), TTSTransientError("timeout", "timed out")],
    )

    _, outcome = await _synthesize(db_session, clock, tts)

    assert outcome == SynthesisOutcome.READY
    assert tts.calls == ["give up"] * 3
    assert (await _reload(db_session, clip.id)).status == AudioStatus.READY
    logs = await _logs(db_session)
    assert [(log.success, log.error_code, log.input_characters) for log in logs] == [
        (False, "unavailable", None),
        (False, "timeout", None),
        (True, None, 7),
    ]
    assert all(log.estimated_cost_usd == 0 for log in logs)


async def test_third_transient_failure_marks_failed(
    db_session: AsyncSession, clock: FakeClock
) -> None:
    user = await _user(db_session)
    clip = await _clip(db_session, user, "give up")
    tts = FakeTTSProvider([TTSTransientError("unavailable", "503") for _ in range(3)])
    storage = InMemoryAudioStorage()

    _, outcome = await _synthesize(db_session, clock, tts, storage)

    assert outcome == SynthesisOutcome.FAILED
    failed = await _reload(db_session, clip.id)
    assert (failed.status, failed.attempts, failed.last_error_code, failed.processing_id) == (
        AudioStatus.FAILED,
        3,
        "unavailable",
        None,
    )
    assert storage.files == {}
    assert len(await _logs(db_session)) == 3


async def test_attempts_continue_after_a_restart(
    db_session: AsyncSession, clock: FakeClock
) -> None:
    user = await _user(db_session)
    clip = await _clip(db_session, user, "give up", attempts=2)
    tts = FakeTTSProvider([TTSTransientError("unavailable", "503")])

    _, outcome = await _synthesize(db_session, clock, tts)

    assert outcome == SynthesisOutcome.FAILED
    assert (await _reload(db_session, clip.id)).attempts == 3


async def test_config_error_returns_clip_to_queue_without_spending_attempts(
    db_session: AsyncSession, clock: FakeClock
) -> None:
    user = await _user(db_session)
    clip = await _clip(db_session, user, "give up", attempts=1)
    tts = FakeTTSProvider([TTSConfigError("credentials_missing", "no file")])

    _, outcome = await _synthesize(db_session, clock, tts)

    assert outcome == SynthesisOutcome.CONFIG_ERROR
    pending = await _reload(db_session, clip.id)
    assert (pending.status, pending.attempts, pending.processing_id, pending.last_error_code) == (
        AudioStatus.PENDING,
        1,
        None,
        "credentials_missing",
    )
    [log] = await _logs(db_session)
    assert (log.success, log.error_code, log.estimated_cost_usd) == (
        False,
        "credentials_missing",
        Decimal(0),
    )


async def test_clip_removed_during_the_call_discards_the_file(
    db_session: AsyncSession, clock: FakeClock
) -> None:
    user = await _user(db_session)
    clip = await _clip(db_session, user, "give up")
    claimed = await _claim(db_session)
    await db_session.execute(delete(AudioClip).where(AudioClip.id == clip.id))
    await db_session.commit()
    storage = InMemoryAudioStorage()

    outcome = await run_synthesis(db_session, claimed, FakeTTSProvider(), storage, clock, CONFIG)

    assert outcome == SynthesisOutcome.DISCARDED
    assert storage.files == {}
    # A chamada foi feita: o gasto continua registrado.
    assert len(await _logs(db_session)) == 1


async def test_clip_reclaimed_by_another_processing_is_not_overwritten(
    db_session: AsyncSession, clock: FakeClock
) -> None:
    user = await _user(db_session)
    clip = await _clip(db_session, user, "give up")
    claimed = await _claim(db_session)
    await db_session.execute(
        update(AudioClip).where(AudioClip.id == clip.id).values(processing_id=uuid.uuid4())
    )
    await db_session.commit()

    outcome = await run_synthesis(
        db_session, claimed, FakeTTSProvider(), InMemoryAudioStorage(), clock, CONFIG
    )

    assert outcome == SynthesisOutcome.DISCARDED
    assert (await _reload(db_session, clip.id)).status == AudioStatus.GENERATING


async def test_discard_keeps_the_file_written_by_the_other_processing(
    db_session: AsyncSession, clock: FakeClock
) -> None:
    # Worker reiniciado durante a síntese da API: as duas reservas gravam a mesma chave.
    user = await _user(db_session)
    clip = await _clip(db_session, user, "give up")
    claimed = await _claim(db_session)
    key = storage_key(user.id, clip.id)
    storage = InMemoryAudioStorage()
    await storage.save(key, b"from-the-other-processing")
    await db_session.execute(
        update(AudioClip)
        .where(AudioClip.id == clip.id)
        .values(status=AudioStatus.READY, processing_id=None)
    )
    await db_session.commit()

    outcome = await run_synthesis(db_session, claimed, FakeTTSProvider(), storage, clock, CONFIG)

    assert outcome == SynthesisOutcome.DISCARDED
    assert key in storage.files
    assert (await _reload(db_session, clip.id)).status == AudioStatus.READY


async def test_reset_returns_interrupted_clips_to_their_queue_position(
    db_session: AsyncSession,
) -> None:
    user = await _user(db_session)
    queued_at = NOW - timedelta(hours=1)
    clip = await _clip(
        db_session,
        user,
        "give up",
        status=AudioStatus.GENERATING,
        processing_id=uuid.uuid4(),
        queued_at=queued_at,
    )
    await _clip(db_session, user, "look after", status=AudioStatus.READY)

    assert await reset_interrupted_audio(db_session) == 1

    reset = await _reload(db_session, clip.id)
    assert (reset.status, reset.processing_id, reset.queued_at) == (
        AudioStatus.PENDING,
        None,
        queued_at,
    )


async def test_audio_cost_stays_out_of_avg_cost_per_term(
    db_session: AsyncSession, clock: FakeClock
) -> None:
    user = await _user(db_session)
    await make_call_log(db_session, user, "0.002", NOW, outcome=ProcessingOutcome.READY)
    await make_tts_log(db_session, user, 900_000, NOW - timedelta(hours=1))
    await _clip(db_session, user, "Never give up.")

    await _synthesize(db_session, clock, config=NO_STOP)

    assert (await _logs(db_session))[-1].estimated_cost_usd > 0
    assert await avg_cost_per_term(db_session, user.id, NOW) == Decimal("0.002")


# --- Unidade de trabalho do worker ---


async def test_process_next_audio_with_empty_queue(
    db_session: AsyncSession, clock: FakeClock
) -> None:
    outcome = await process_next_audio(
        single_session_factory(db_session),
        FakeTTSProvider(),
        InMemoryAudioStorage(),
        clock,
        CONFIG,
    )

    assert outcome is None


async def test_unexpected_error_returns_clip_to_queue(
    db_session: AsyncSession, clock: FakeClock
) -> None:
    user = await _user(db_session)
    clip = await _clip(db_session, user, "give up")

    class BrokenStorage(InMemoryAudioStorage):
        async def save(self, key: str, data: bytes) -> None:
            raise PermissionError("read-only")

    outcome = await process_next_audio(
        single_session_factory(db_session),
        FakeTTSProvider(),
        BrokenStorage(),
        clock,
        CONFIG,
    )

    assert outcome == SynthesisOutcome.UNEXPECTED_ERROR
    pending = await _reload(db_session, clip.id)
    assert (pending.status, pending.attempts, pending.processing_id, pending.last_error_code) == (
        AudioStatus.PENDING,
        0,
        None,
        "unexpected_error",
    )
