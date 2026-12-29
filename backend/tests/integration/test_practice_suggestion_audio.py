"""Áudio da versão sugerida na própria requisição do envio (RF-011, RN-011, blueprint §6.4)."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.adapters.db.models import AudioClip, ProviderCallLog, User
from app.application.audio.lookup import AudioRef
from app.application.practice.suggestion_audio import ensure_suggestion_audio
from app.domain.audio import AudioConfig, AudioStatus, AudioUiStatus, storage_key
from app.domain.enrichment import ProviderOperation
from app.domain.languages import Language
from app.ports.tts import TTSConfigError, TTSTransientError
from tests.factories import (
    make_audio_clip,
    make_call_log,
    make_service_limits,
    make_tts_log,
    set_daily_limit,
    single_session_factory,
)
from tests.fakes.audio_storage import InMemoryAudioStorage
from tests.fakes.clock import FakeClock
from tests.fakes.tts import FakeTTSProvider

VOICE = "en-US-Chirp3-HD-Achird"
NOW = datetime(2026, 12, 15, 15, tzinfo=UTC)
TEXT = "I gave up because I was grumpy."
CONFIG = AudioConfig(
    voices={Language.EN: VOICE, Language.KO: None},
    usd_per_mchar=Decimal("30"),
    free_chars_per_month=900_000,
    stop_at_free_tier=True,
    retry_base_seconds=0,
    config_error_pause_seconds=600,
)


@pytest.fixture
async def user(db_session: AsyncSession) -> User:
    user = User(email="suggestion@example.com", password_hash="x")
    db_session.add(user)
    await db_session.flush()
    return user


async def _ensure(
    db: AsyncSession,
    user: User,
    tts: FakeTTSProvider,
    storage: InMemoryAudioStorage | None = None,
    text: str = TEXT,
) -> AudioRef:
    return await ensure_suggestion_audio(
        single_session_factory(db),
        tts,
        storage or InMemoryAudioStorage(),
        FakeClock(NOW),
        CONFIG,
        user_id=user.id,
        language=Language.EN,
        text=text,
    )


async def _clip(db: AsyncSession, user: User) -> AudioClip:
    clip = await db.scalar(
        select(AudioClip)
        .where(AudioClip.user_id == user.id)
        .execution_options(populate_existing=True)
    )
    assert clip is not None
    return clip


async def _tts_logs(db: AsyncSession) -> list[ProviderCallLog]:
    return list(
        await db.scalars(
            select(ProviderCallLog).where(
                ProviderCallLog.operation == ProviderOperation.SYNTHESIZE_SPEECH
            )
        )
    )


async def test_new_text_is_synthesized_and_stored(db_session: AsyncSession, user: User) -> None:
    tts = FakeTTSProvider()
    storage = InMemoryAudioStorage()

    ref = await _ensure(db_session, user, tts, storage, text=f"  {TEXT}  ")

    clip = await _clip(db_session, user)
    assert ref == AudioRef(AudioUiStatus.READY, clip.id)
    assert tts.calls == [TEXT]
    assert (clip.text, clip.voice, clip.status, clip.processing_id) == (
        TEXT,
        VOICE,
        AudioStatus.READY,
        None,
    )
    assert storage.files[storage_key(user.id, clip.id)] == f"mp3:{TEXT}".encode()
    [log] = await _tts_logs(db_session)
    assert (log.success, log.input_characters, log.estimated_cost_usd) == (
        True,
        len(TEXT),
        Decimal(0),
    )


async def test_cost_is_real_beyond_the_free_tier(db_session: AsyncSession, user: User) -> None:
    await make_tts_log(db_session, user, 899_990, NOW)

    ref = await _ensure(db_session, user, FakeTTSProvider())

    assert ref.status == AudioUiStatus.READY
    logs = [log for log in await _tts_logs(db_session) if log.input_characters == len(TEXT)]
    # 31 caracteres, 10 dentro da franquia: 21 cobrados a US$ 30 por milhão.
    assert logs[0].estimated_cost_usd == Decimal("0.00063000")


async def test_ready_text_is_reused_without_a_call(db_session: AsyncSession, user: User) -> None:
    clip = await make_audio_clip(db_session, user, TEXT, status=AudioStatus.READY)
    tts = FakeTTSProvider()

    ref = await _ensure(db_session, user, tts)

    assert ref == AudioRef(AudioUiStatus.READY, clip.id)
    assert tts.calls == []


async def test_failed_clip_is_returned_without_a_call(db_session: AsyncSession, user: User) -> None:
    clip = await make_audio_clip(db_session, user, TEXT, status=AudioStatus.FAILED, attempts=3)
    tts = FakeTTSProvider()

    ref = await _ensure(db_session, user, tts)

    assert ref == AudioRef(AudioUiStatus.FAILED, clip.id)
    assert tts.calls == []


async def test_clip_generating_elsewhere_is_left_alone(
    db_session: AsyncSession, user: User
) -> None:
    clip = await make_audio_clip(
        db_session, user, TEXT, status=AudioStatus.GENERATING, processing_id=uuid.uuid7()
    )
    tts = FakeTTSProvider()

    ref = await _ensure(db_session, user, tts)

    assert ref == AudioRef(AudioUiStatus.GENERATING, clip.id)
    assert tts.calls == []


async def test_clip_locked_by_the_worker_is_skipped(engine: AsyncEngine) -> None:
    sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
    async with sessionmaker() as db:
        user = User(email="suggestion-locked@example.com", password_hash="x")
        db.add(user)
        await db.flush()
        clip = await make_audio_clip(db, user, TEXT)
        await db.commit()
    tts = FakeTTSProvider()
    try:
        async with sessionmaker() as worker:
            # O worker reservou a linha e ainda não fez commit.
            await worker.scalar(select(AudioClip).where(AudioClip.id == clip.id).with_for_update())
            ref = await ensure_suggestion_audio(
                sessionmaker,
                tts,
                InMemoryAudioStorage(),
                FakeClock(NOW),
                CONFIG,
                user_id=user.id,
                language=Language.EN,
                text=TEXT,
            )
            await worker.rollback()
    finally:
        async with sessionmaker() as db:
            await db.execute(delete(User).where(User.id == user.id))
            await db.commit()

    assert ref == AudioRef(AudioUiStatus.GENERATING, clip.id)
    assert tts.calls == []


async def test_free_tier_lock_leaves_the_clip_pending(db_session: AsyncSession, user: User) -> None:
    await make_tts_log(db_session, user, 900_000, NOW)
    tts = FakeTTSProvider()

    ref = await _ensure(db_session, user, tts)

    clip = await _clip(db_session, user)
    assert ref == AudioRef(AudioUiStatus.GENERATING, clip.id)
    assert (clip.status, clip.processing_id) == (AudioStatus.PENDING, None)
    assert tts.calls == []


async def test_daily_limit_leaves_the_clip_pending(db_session: AsyncSession, user: User) -> None:
    await set_daily_limit(db_session, user, "0.01")
    await make_call_log(db_session, user, "0.01", NOW)
    tts = FakeTTSProvider()

    ref = await _ensure(db_session, user, tts)

    clip = await _clip(db_session, user)
    assert ref == AudioRef(AudioUiStatus.GENERATING, clip.id)
    assert clip.status == AudioStatus.PENDING
    assert tts.calls == []


async def test_global_limit_leaves_the_clip_pending(db_session: AsyncSession, user: User) -> None:
    await make_service_limits(db_session, "0")
    tts = FakeTTSProvider()

    ref = await _ensure(db_session, user, tts)

    clip = await _clip(db_session, user)
    assert ref == AudioRef(AudioUiStatus.GENERATING, clip.id)
    assert clip.status == AudioStatus.PENDING
    assert tts.calls == []


async def test_transient_failure_counts_an_attempt_and_stays_pending(
    db_session: AsyncSession, user: User
) -> None:
    tts = FakeTTSProvider([TTSTransientError("timeout", "slow", latency_ms=8000)])

    ref = await _ensure(db_session, user, tts)

    clip = await _clip(db_session, user)
    assert ref == AudioRef(AudioUiStatus.GENERATING, clip.id)
    assert (clip.status, clip.attempts, clip.last_error_code, clip.processing_id) == (
        AudioStatus.PENDING,
        1,
        "timeout",
        None,
    )
    assert len(tts.calls) == 1
    [log] = await _tts_logs(db_session)
    assert (log.success, log.error_code) == (False, "timeout")


async def test_third_accumulated_failure_marks_the_clip_failed(
    db_session: AsyncSession, user: User
) -> None:
    await make_audio_clip(db_session, user, TEXT, attempts=2)
    tts = FakeTTSProvider([TTSTransientError("http_503", "unavailable", latency_ms=100)])

    ref = await _ensure(db_session, user, tts)

    clip = await _clip(db_session, user)
    assert ref == AudioRef(AudioUiStatus.FAILED, clip.id)
    assert (clip.status, clip.attempts) == (AudioStatus.FAILED, 3)


async def test_config_error_does_not_spend_an_attempt(db_session: AsyncSession, user: User) -> None:
    tts = FakeTTSProvider([TTSConfigError("http_403", "denied", latency_ms=50)])

    ref = await _ensure(db_session, user, tts)

    clip = await _clip(db_session, user)
    assert ref == AudioRef(AudioUiStatus.GENERATING, clip.id)
    assert (clip.status, clip.attempts, clip.last_error_code) == (
        AudioStatus.PENDING,
        0,
        "http_403",
    )
    [log] = await _tts_logs(db_session)
    assert log.success is False


class _BrokenStorage(InMemoryAudioStorage):
    async def save(self, key: str, data: bytes) -> None:
        raise OSError("disk full")


async def test_unexpected_error_returns_generating_and_requeues(
    db_session: AsyncSession, user: User
) -> None:
    ref = await _ensure(db_session, user, FakeTTSProvider(), _BrokenStorage())

    clip = await _clip(db_session, user)
    assert ref == AudioRef(AudioUiStatus.GENERATING, clip.id)
    assert (clip.status, clip.processing_id, clip.last_error_code) == (
        AudioStatus.PENDING,
        None,
        "unexpected_error",
    )


async def test_korean_round_uses_the_korean_voice(db_session: AsyncSession, user: User) -> None:
    config = AudioConfig(
        voices={Language.EN: VOICE, Language.KO: "ko-KR-Chirp3-HD-Achernar"},
        usd_per_mchar=Decimal("30"),
        free_chars_per_month=900_000,
        stop_at_free_tier=True,
        retry_base_seconds=0,
        config_error_pause_seconds=600,
    )
    tts = FakeTTSProvider()

    ref = await ensure_suggestion_audio(
        single_session_factory(db_session),
        tts,
        InMemoryAudioStorage(),
        FakeClock(NOW),
        config,
        user_id=user.id,
        language=Language.KO,
        text="저는 포기했어요.",
    )

    clip = await _clip(db_session, user)
    assert ref == AudioRef(AudioUiStatus.READY, clip.id)
    assert (tts.voices, clip.voice) == (["ko-KR-Chirp3-HD-Achernar"], "ko-KR-Chirp3-HD-Achernar")


async def test_language_without_voice_does_not_synthesize(
    db_session: AsyncSession, user: User
) -> None:
    tts = FakeTTSProvider()

    ref = await ensure_suggestion_audio(
        single_session_factory(db_session),
        tts,
        InMemoryAudioStorage(),
        FakeClock(NOW),
        CONFIG,
        user_id=user.id,
        language=Language.KO,
        text="저는 포기했어요.",
    )

    assert ref == AudioRef(AudioUiStatus.FAILED, None)
    assert tts.calls == []
