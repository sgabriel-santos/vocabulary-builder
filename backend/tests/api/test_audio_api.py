import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import AudioClip, User
from app.api.deps import audio_storage
from app.domain.audio import AudioStatus, storage_key
from tests.factories import make_audio_clip, make_call_log, set_daily_limit
from tests.fakes.audio_storage import InMemoryAudioStorage

AUDIO = "/api/v1/audio"
MP3 = b"ID3-fake-mp3-bytes"
NOW = datetime(2026, 1, 1, 12, tzinfo=UTC)


@pytest.fixture
def storage(app: FastAPI, tmp_path: Path) -> InMemoryAudioStorage:
    storage = InMemoryAudioStorage(tmp_path)
    app.dependency_overrides[audio_storage] = lambda: storage
    return storage


async def _ready_clip(
    db: AsyncSession, user: User, storage: InMemoryAudioStorage, text: str = "give up"
) -> AudioClip:
    clip = await make_audio_clip(db, user, text, status=AudioStatus.READY)
    storage.files[storage_key(user.id, clip.id)] = MP3
    return clip


async def _stored(db: AsyncSession, clip_id: uuid.UUID) -> AudioClip:
    clip = await db.scalar(
        select(AudioClip).where(AudioClip.id == clip_id).execution_options(populate_existing=True)
    )
    assert clip is not None
    return clip


# --- GET /audio/{clip_id} (RN-008, RN-009) ---


async def test_serves_ready_clip_with_cache_headers(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    storage: InMemoryAudioStorage,
) -> None:
    clip = await _ready_clip(db_session, user, storage)

    response = await auth_client.get(f"{AUDIO}/{clip.id}")

    assert response.status_code == 200
    assert response.headers["content-type"] == "audio/mpeg"
    assert response.headers["cache-control"] == "private, max-age=31536000, immutable"
    assert response.headers["accept-ranges"] == "bytes"
    assert response.content == MP3


async def test_serves_byte_range(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    storage: InMemoryAudioStorage,
) -> None:
    clip = await _ready_clip(db_session, user, storage)

    response = await auth_client.get(f"{AUDIO}/{clip.id}", headers={"Range": "bytes=0-1"})

    assert response.status_code == 206
    assert response.content == MP3[:2]
    assert response.headers["content-range"] == f"bytes 0-1/{len(MP3)}"


async def test_requires_session(
    client: AsyncClient, db_session: AsyncSession, user: User, storage: InMemoryAudioStorage
) -> None:
    clip = await _ready_clip(db_session, user, storage)

    response = await client.get(f"{AUDIO}/{clip.id}")

    assert response.status_code == 401


async def test_clip_of_other_user_is_not_found(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    other_user: User,
    storage: InMemoryAudioStorage,
) -> None:
    clip = await _ready_clip(db_session, other_user, storage)

    response = await auth_client.get(f"{AUDIO}/{clip.id}")

    assert response.status_code == 404
    assert response.json() == {"detail": {"code": "audio_not_found"}}


async def test_unknown_clip_is_not_found(
    auth_client: AsyncClient, storage: InMemoryAudioStorage
) -> None:
    response = await auth_client.get(f"{AUDIO}/{uuid.uuid4()}")

    assert response.status_code == 404
    assert response.json() == {"detail": {"code": "audio_not_found"}}


@pytest.mark.parametrize(
    "status", [AudioStatus.PENDING, AudioStatus.GENERATING, AudioStatus.FAILED]
)
async def test_clip_not_ready_is_not_found(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    storage: InMemoryAudioStorage,
    status: AudioStatus,
) -> None:
    clip = await make_audio_clip(db_session, user, "give up", status=status)

    response = await auth_client.get(f"{AUDIO}/{clip.id}")

    assert response.status_code == 404
    assert (await _stored(db_session, clip.id)).status == status


async def test_missing_file_requeues_clip(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    storage: InMemoryAudioStorage,
) -> None:
    clip = await make_audio_clip(db_session, user, "give up", status=AudioStatus.READY, attempts=2)

    response = await auth_client.get(f"{AUDIO}/{clip.id}")

    assert response.status_code == 404
    assert response.json() == {"detail": {"code": "audio_not_found"}}
    stored = await _stored(db_session, clip.id)
    assert (stored.status, stored.attempts, stored.processing_id) == ("pending", 0, None)
    assert stored.queued_at == NOW


async def test_openapi_documents_audio_as_mpeg(client: AsyncClient) -> None:
    spec = (await client.get("/api/openapi.json")).json()

    content = spec["paths"]["/api/v1/audio/{clip_id}"]["get"]["responses"]["200"]["content"]
    assert list(content) == ["audio/mpeg"]


# --- POST /audio/{clip_id}/retry (RF-004) ---


async def test_retry_requeues_failed_clip(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    clip = await make_audio_clip(
        db_session,
        user,
        "give up",
        status=AudioStatus.FAILED,
        attempts=3,
        last_error_code="unavailable",
        queued_at=NOW - timedelta(days=2),
    )

    response = await auth_client.post(f"{AUDIO}/{clip.id}/retry")

    assert response.status_code == 200
    assert response.json() == {"status": "generating", "clip_id": str(clip.id)}
    stored = await _stored(db_session, clip.id)
    assert (stored.status, stored.attempts, stored.last_error_code) == ("pending", 0, None)
    assert stored.queued_at == NOW


@pytest.mark.parametrize("status", [AudioStatus.PENDING, AudioStatus.GENERATING, AudioStatus.READY])
async def test_retry_only_from_failed(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, status: AudioStatus
) -> None:
    clip = await make_audio_clip(db_session, user, "give up", status=status)

    response = await auth_client.post(f"{AUDIO}/{clip.id}/retry")

    assert response.status_code == 409
    assert response.json() == {"detail": {"code": "audio_not_failed"}}
    assert (await _stored(db_session, clip.id)).status == status


async def test_retry_refused_with_daily_limit_reached(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    await set_daily_limit(db_session, user, "0.10")
    await make_call_log(db_session, user, "0.10", NOW - timedelta(hours=1))
    clip = await make_audio_clip(db_session, user, "give up", status=AudioStatus.FAILED, attempts=3)

    response = await auth_client.post(f"{AUDIO}/{clip.id}/retry")

    assert response.status_code == 409
    assert response.json() == {
        "detail": {"code": "daily_limit_reached", "spent": "0.10000000", "limit": "0.10"}
    }
    stored = await _stored(db_session, clip.id)
    assert (stored.status, stored.attempts) == ("failed", 3)


async def test_retry_of_other_user_clip_is_not_found(
    auth_client: AsyncClient, db_session: AsyncSession, other_user: User
) -> None:
    clip = await make_audio_clip(db_session, other_user, "give up", status=AudioStatus.FAILED)

    response = await auth_client.post(f"{AUDIO}/{clip.id}/retry")

    assert response.status_code == 404
    assert response.json() == {"detail": {"code": "audio_not_found"}}
    assert (await _stored(db_session, clip.id)).status == "failed"


async def test_retry_requires_session(
    client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    clip = await make_audio_clip(db_session, user, "give up", status=AudioStatus.FAILED)

    response = await client.post(f"{AUDIO}/{clip.id}/retry")

    assert response.status_code == 401
