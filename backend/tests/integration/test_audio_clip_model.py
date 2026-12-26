import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy import delete, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import AudioClip, ProviderCallLog, User, UserSettings
from app.domain.audio import AudioStatus
from app.domain.enrichment import ProviderOperation
from tests.factories import make_audio_clip

NOW = datetime(2026, 12, 7, 15, tzinfo=UTC)


async def _user(db: AsyncSession, email: str = "audio@example.com") -> User:
    user = User(email=email, password_hash="x")
    db.add(user)
    await db.flush()
    return user


async def test_new_clip_defaults(db_session: AsyncSession) -> None:
    clip = await make_audio_clip(db_session, await _user(db_session), "  give up ")
    await db_session.refresh(clip)

    assert clip.text == "give up"
    assert (clip.status, clip.attempts) == ("pending", 0)
    assert clip.processing_id is None and clip.ready_at is None
    assert len(clip.text_hash) == 32


async def test_same_text_and_voice_is_unique_per_user(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    await make_audio_clip(db_session, user, "give up")

    with pytest.raises(IntegrityError, match="uq_audio_clips_user_id_voice_text_hash"):
        await make_audio_clip(db_session, user, " give up")


async def test_same_text_is_allowed_for_other_user_or_voice(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    await make_audio_clip(db_session, user, "give up")

    await make_audio_clip(db_session, await _user(db_session, "other@example.com"), "give up")
    await make_audio_clip(db_session, user, "give up", voice="en-US-Chirp3-HD-Charon")

    assert await db_session.scalar(select(func.count()).select_from(AudioClip)) == 3


async def test_status_is_restricted(db_session: AsyncSession) -> None:
    clip = await make_audio_clip(db_session, await _user(db_session), "give up")

    with pytest.raises(IntegrityError, match="ck_audio_clips_status"):
        await db_session.execute(
            text("UPDATE audio_clips SET status = 'done' WHERE id = :id"), {"id": clip.id}
        )


@pytest.mark.parametrize("attempts", [-1, 4])
async def test_attempts_range(db_session: AsyncSession, attempts: int) -> None:
    user = await _user(db_session)

    with pytest.raises(IntegrityError, match="ck_audio_clips_attempts_range"):
        await make_audio_clip(db_session, user, "give up", attempts=attempts)


async def test_attempts_accepts_the_limit(db_session: AsyncSession) -> None:
    clip = await make_audio_clip(
        db_session, await _user(db_session), "give up", status=AudioStatus.FAILED, attempts=3
    )

    assert clip.attempts == 3


async def test_deleting_user_cascades_clips(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    await make_audio_clip(db_session, user, "give up")

    await db_session.execute(delete(User).where(User.id == user.id))

    assert await db_session.scalar(select(func.count()).select_from(AudioClip)) == 0


async def test_queue_index_is_partial_on_pending(db_session: AsyncSession) -> None:
    indexdef = await db_session.scalar(
        text("SELECT indexdef FROM pg_indexes WHERE indexname = 'ix_audio_clips_queue'")
    )

    assert indexdef is not None
    assert "(queued_at, id)" in indexdef
    assert "WHERE ((status)::text = 'pending'::text)" in indexdef


async def test_call_log_accepts_speech_synthesis(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    db_session.add(
        ProviderCallLog(
            user_id=user.id,
            processing_id=uuid.uuid4(),
            provider="google_cloud_tts",
            model="en-US-Chirp3-HD-Achird",
            operation=ProviderOperation.SYNTHESIZE_SPEECH.value,
            input_characters=42,
            latency_ms=700,
            estimated_cost_usd=Decimal(0),
            success=True,
            created_at=NOW,
        )
    )
    await db_session.flush()

    log = await db_session.scalar(select(ProviderCallLog))
    assert log is not None
    assert (log.operation, log.input_characters, log.term_id) == ("synthesize_speech", 42, None)


async def test_audio_settings_defaults(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    db_session.add(UserSettings(user_id=user.id))
    await db_session.flush()

    settings = await db_session.get(UserSettings, user.id)
    assert settings is not None
    await db_session.refresh(settings)
    assert (settings.autoplay_term, settings.autoplay_sentence) == (False, False)
    assert settings.sound_effects is True
