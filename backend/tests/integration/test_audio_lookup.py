from collections.abc import Iterator
from typing import Any

import pytest
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.adapters.db.models import User
from app.application.audio.lookup import AudioRef, audio_refs
from app.domain.audio import AudioStatus, AudioUiStatus
from tests.factories import make_audio_clip

VOICE = "en-US-Chirp3-HD-Achird"


@pytest.fixture
async def user(db_session: AsyncSession) -> User:
    user = User(email="lookup@example.com", password_hash="x")
    db_session.add(user)
    await db_session.flush()
    return user


@pytest.fixture
async def other_user(db_session: AsyncSession) -> User:
    user = User(email="other-lookup@example.com", password_hash="x")
    db_session.add(user)
    await db_session.flush()
    return user


@pytest.fixture
def statements(engine: AsyncEngine) -> Iterator[list[str]]:
    captured: list[str] = []

    def _capture(*args: Any) -> None:
        captured.append(args[2])

    event.listen(engine.sync_engine, "before_cursor_execute", _capture)
    yield captured
    event.remove(engine.sync_engine, "before_cursor_execute", _capture)


async def test_maps_each_status(db_session: AsyncSession, user: User) -> None:
    clips = {
        status: await make_audio_clip(db_session, user, f"text {status}", status=status)
        for status in AudioStatus
    }

    refs = await audio_refs(
        db_session,
        user_id=user.id,
        voice=VOICE,
        texts=[*(f"text {s}" for s in AudioStatus), "no row yet"],
    )

    assert refs == {
        "text pending": AudioRef(AudioUiStatus.GENERATING, clips[AudioStatus.PENDING].id),
        "text generating": AudioRef(AudioUiStatus.GENERATING, clips[AudioStatus.GENERATING].id),
        "text ready": AudioRef(AudioUiStatus.READY, clips[AudioStatus.READY].id),
        "text failed": AudioRef(AudioUiStatus.FAILED, clips[AudioStatus.FAILED].id),
        "no row yet": AudioRef(AudioUiStatus.GENERATING, None),
    }


async def test_ignores_other_voice_and_other_user(
    db_session: AsyncSession, user: User, other_user: User
) -> None:
    await make_audio_clip(db_session, user, "give up", voice="en-US-Old", status=AudioStatus.READY)
    await make_audio_clip(db_session, other_user, "give up", status=AudioStatus.READY)

    refs = await audio_refs(db_session, user_id=user.id, voice=VOICE, texts=["give up"])

    assert refs == {"give up": AudioRef(AudioUiStatus.GENERATING, None)}


async def test_trims_texts_and_skips_blank_ones(db_session: AsyncSession, user: User) -> None:
    clip = await make_audio_clip(db_session, user, "Never give up.", status=AudioStatus.READY)

    refs = await audio_refs(
        db_session, user_id=user.id, voice=VOICE, texts=["  Never give up.\n", "   ", ""]
    )

    assert refs == {"  Never give up.\n": AudioRef(AudioUiStatus.READY, clip.id)}


async def test_uses_a_single_query(
    db_session: AsyncSession, user: User, statements: list[str]
) -> None:
    for text in ("a", "b", "c"):
        await make_audio_clip(db_session, user, text, status=AudioStatus.READY)
    statements.clear()

    refs = await audio_refs(db_session, user_id=user.id, voice=VOICE, texts=["a", "b", "c", "d"])

    assert len(refs) == 4
    assert len(statements) == 1


async def test_no_query_without_texts(
    db_session: AsyncSession, user: User, statements: list[str]
) -> None:
    assert await audio_refs(db_session, user_id=user.id, voice=VOICE, texts=[" "]) == {}
    assert statements == []


async def test_voice_none_marks_everything_failed_without_clip(
    db_session: AsyncSession, user: User
) -> None:
    await make_audio_clip(db_session, user, "give up", status=AudioStatus.READY)

    refs = await audio_refs(db_session, user_id=user.id, voice=None, texts=["give up"])

    assert refs == {"give up": AudioRef(AudioUiStatus.FAILED, None)}
