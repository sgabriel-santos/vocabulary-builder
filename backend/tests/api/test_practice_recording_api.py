"""Upload e entrega das gravações (RF-012, RF-013, RN-012, RN-016)."""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import PracticeAttempt, PracticeRound, User
from app.api.deps import audio_storage, practice_config
from app.application.practice.config import PracticeConfig
from app.domain.practice import recording_key
from tests.factories import make_practice_attempt, make_practice_round, make_term
from tests.fakes.audio_storage import InMemoryAudioStorage
from tests.fakes.clock import FakeClock

MAX_BYTES = 1_000
MP4 = b"\0\0\0\x18ftypM4A " + b"\x01" * 40
WEBM = b"\x1a\x45\xdf\xa3" + b"\x02" * 40
OGG = b"OggS" + b"\x03" * 40
T0 = datetime(2026, 3, 1, 12, tzinfo=UTC)


@pytest.fixture
def storage(app: FastAPI, tmp_path: Path) -> InMemoryAudioStorage:
    storage = InMemoryAudioStorage(tmp_path)
    app.dependency_overrides[audio_storage] = lambda: storage
    return storage


@pytest.fixture(autouse=True)
def _small_limit(app: FastAPI) -> None:
    app.dependency_overrides[practice_config] = lambda: PracticeConfig(
        input_usd_per_mtok=Decimal("0.1"),
        output_usd_per_mtok=Decimal("0.4"),
        retry_delay_seconds=0,
        recording_max_bytes=MAX_BYTES,
    )


def _upload_url(attempt_id: uuid.UUID) -> str:
    return f"/api/v1/practice/attempts/{attempt_id}/recording"


def _file_url(recording_id: uuid.UUID | str) -> str:
    return f"/api/v1/practice/recordings/{recording_id}"


async def _attempt(db: AsyncSession, user: User, **overrides: Any) -> PracticeAttempt:
    term = await make_term(db, user, "give up")
    practice_round = await make_practice_round(db, user, [term])
    return await make_practice_attempt(db, practice_round, **overrides)


async def _put(
    client: AsyncClient, attempt_id: uuid.UUID, data: bytes, content_type: str = "audio/mp4"
) -> Any:
    return await client.put(
        _upload_url(attempt_id), content=data, headers={"Content-Type": content_type}
    )


async def _stored(db: AsyncSession, attempt_id: uuid.UUID) -> PracticeAttempt:
    attempt = await db.scalar(
        select(PracticeAttempt)
        .where(PracticeAttempt.id == attempt_id)
        .execution_options(populate_existing=True)
    )
    assert attempt is not None
    return attempt


# --- upload ---


async def test_upload_mp4_saves_file_and_row(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    storage: InMemoryAudioStorage,
    fake_clock: FakeClock,
) -> None:
    attempt = await _attempt(db_session, user)

    response = await _put(auth_client, attempt.id, MP4)

    assert response.status_code == 200, response.text
    body = response.json()
    recording_id = uuid.UUID(body["recording_id"])
    assert body["mime_type"] == "audio/mp4"
    assert body["recorded_at"] == fake_clock.now().isoformat().replace("+00:00", "Z")
    stored = await _stored(db_session, attempt.id)
    assert (
        stored.recording_id,
        stored.recording_mime_type,
        stored.recording_size_bytes,
        stored.recorded_at,
    ) == (recording_id, "audio/mp4", len(MP4), fake_clock.now())
    assert storage.files == {f"recordings/{user.id}/{recording_id}.m4a": MP4}


@pytest.mark.parametrize(
    ("content_type", "data", "mime", "ext"),
    [
        ("audio/webm;codecs=opus", WEBM, "audio/webm", "webm"),
        ("audio/webm", WEBM, "audio/webm", "webm"),
        ("audio/ogg; codecs=opus", OGG, "audio/ogg", "ogg"),
    ],
)
async def test_upload_accepts_webm_and_ogg(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    storage: InMemoryAudioStorage,
    content_type: str,
    data: bytes,
    mime: str,
    ext: str,
) -> None:
    attempt = await _attempt(db_session, user)

    response = await _put(auth_client, attempt.id, data, content_type)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["mime_type"] == mime
    assert list(storage.files) == [f"recordings/{user.id}/{body['recording_id']}.{ext}"]


async def test_rerecording_replaces_and_deletes_previous_file(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    storage: InMemoryAudioStorage,
) -> None:
    attempt = await _attempt(db_session, user)
    first = (await _put(auth_client, attempt.id, MP4)).json()

    response = await _put(auth_client, attempt.id, WEBM, "audio/webm;codecs=opus")

    assert response.status_code == 200
    second = response.json()
    assert second["recording_id"] != first["recording_id"]
    stored = await _stored(db_session, attempt.id)
    assert str(stored.recording_id) == second["recording_id"]
    assert stored.recording_mime_type == "audio/webm"
    assert storage.files == {f"recordings/{user.id}/{second['recording_id']}.webm": WEBM}


@pytest.mark.parametrize(
    ("content_type", "data"),
    [
        ("audio/mp4", b""),
        ("audio/wav", b"RIFF" + b"\0" * 40),
        ("audio/mp4", WEBM),
        ("audio/webm", MP4),
        ("application/octet-stream", MP4),
    ],
)
async def test_upload_rejects_unsupported_content(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    storage: InMemoryAudioStorage,
    content_type: str,
    data: bytes,
) -> None:
    attempt = await _attempt(db_session, user)

    response = await _put(auth_client, attempt.id, data, content_type)

    assert response.status_code == 415
    assert response.json() == {"detail": {"code": "recording_unsupported"}}
    assert storage.files == {}
    assert (await _stored(db_session, attempt.id)).recording_id is None


async def test_upload_too_large_by_content_length(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    storage: InMemoryAudioStorage,
) -> None:
    attempt = await _attempt(db_session, user)

    response = await _put(auth_client, attempt.id, MP4 + b"\0" * MAX_BYTES)

    assert response.status_code == 413
    assert response.json() == {"detail": {"code": "recording_too_large", "max": MAX_BYTES}}
    assert storage.files == {}
    assert (await _stored(db_session, attempt.id)).recording_id is None


async def test_upload_too_large_without_content_length(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    storage: InMemoryAudioStorage,
) -> None:
    attempt = await _attempt(db_session, user)

    async def chunks() -> AsyncIterator[bytes]:
        yield MP4
        for _ in range(3):
            yield b"\0" * 400

    response = await auth_client.put(
        _upload_url(attempt.id), content=chunks(), headers={"Content-Type": "audio/mp4"}
    )

    assert response.request.headers.get("content-length") is None
    assert response.status_code == 413
    assert storage.files == {}
    assert (await _stored(db_session, attempt.id)).recording_id is None


async def test_upload_at_the_limit_is_accepted(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    attempt = await _attempt(db_session, user)
    data = MP4 + b"\0" * (MAX_BYTES - len(MP4))

    response = await _put(auth_client, attempt.id, data)

    assert response.status_code == 200
    assert (await _stored(db_session, attempt.id)).recording_size_bytes == MAX_BYTES


async def test_upload_to_other_users_attempt_is_404(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    other_user: User,
    storage: InMemoryAudioStorage,
) -> None:
    attempt = await _attempt(db_session, other_user)

    response = await _put(auth_client, attempt.id, MP4)

    assert response.status_code == 404
    assert response.json() == {"detail": {"code": "practice_attempt_not_found"}}
    assert storage.files == {}


async def test_upload_to_missing_attempt_is_404(auth_client: AsyncClient) -> None:
    response = await _put(auth_client, uuid.uuid4(), MP4)

    assert response.status_code == 404


async def test_commit_failure_deletes_new_file_and_keeps_previous_recording(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    storage: InMemoryAudioStorage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    attempt = await _attempt(db_session, user)
    first = (await _put(auth_client, attempt.id, MP4)).json()
    attempt_id, user_id = attempt.id, user.id  # o rollback do caso de uso expira os objetos
    # Sem o commit, o rollback do caso de uso desfaria também este setup (savepoint do teste).
    await db_session.commit()

    async def failing_commit() -> None:
        raise RuntimeError("commit failed")

    monkeypatch.setattr(db_session, "commit", failing_commit)

    with pytest.raises(RuntimeError, match="commit failed"):
        await _put(auth_client, attempt_id, WEBM, "audio/webm")

    monkeypatch.undo()
    stored = await _stored(db_session, attempt_id)
    assert str(stored.recording_id) == first["recording_id"]
    assert stored.recording_mime_type == "audio/mp4"
    assert storage.files == {f"recordings/{user_id}/{first['recording_id']}.m4a": MP4}


async def test_upload_requires_session(client: AsyncClient) -> None:
    response = await _put(client, uuid.uuid4(), MP4)

    assert response.status_code == 401


# --- entrega ---


async def test_get_returns_bytes_with_type_and_cache(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    attempt = await _attempt(db_session, user)
    recording_id = (await _put(auth_client, attempt.id, WEBM, "audio/webm;codecs=opus")).json()[
        "recording_id"
    ]

    response = await auth_client.get(_file_url(recording_id))

    assert response.status_code == 200
    assert response.content == WEBM
    assert response.headers["content-type"] == "audio/webm"
    assert response.headers["cache-control"] == "private, max-age=31536000, immutable"


async def test_get_supports_range(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    attempt = await _attempt(db_session, user)
    recording_id = (await _put(auth_client, attempt.id, MP4)).json()["recording_id"]

    response = await auth_client.get(_file_url(recording_id), headers={"Range": "bytes=0-1"})

    assert response.status_code == 206
    assert response.content == MP4[:2]


async def test_get_of_other_users_recording_is_404(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    other_user: User,
    storage: InMemoryAudioStorage,
) -> None:
    recording_id = uuid.uuid7()
    await _attempt(
        db_session,
        other_user,
        recording_id=recording_id,
        recording_mime_type="audio/mp4",
        recording_size_bytes=len(MP4),
        recorded_at=T0,
    )
    await storage.save(recording_key(other_user.id, recording_id, "audio/mp4"), MP4)

    response = await auth_client.get(_file_url(recording_id))

    assert response.status_code == 404
    assert response.json() == {"detail": {"code": "recording_not_found"}}


async def test_get_with_missing_file_is_404(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    storage: InMemoryAudioStorage,
) -> None:
    recording_id = uuid.uuid7()
    await _attempt(
        db_session,
        user,
        recording_id=recording_id,
        recording_mime_type="audio/mp4",
        recording_size_bytes=len(MP4),
        recorded_at=T0,
    )

    response = await auth_client.get(_file_url(recording_id))

    assert response.status_code == 404
    assert response.json() == {"detail": {"code": "recording_not_found"}}


async def test_get_of_unknown_recording_is_404(auth_client: AsyncClient) -> None:
    assert (await auth_client.get(_file_url(uuid.uuid4()))).status_code == 404


async def test_get_requires_session(client: AsyncClient) -> None:
    assert (await client.get(_file_url(uuid.uuid4()))).status_code == 401


async def test_recording_of_deleted_round_is_gone(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    attempt = await _attempt(db_session, user)
    recording_id = (await _put(auth_client, attempt.id, MP4)).json()["recording_id"]
    practice_round = await db_session.get(PracticeRound, attempt.round_id)
    assert practice_round is not None

    deleted = await auth_client.delete(f"/api/v1/practice/rounds/{practice_round.id}")

    assert deleted.status_code == 204
    assert (await auth_client.get(_file_url(recording_id))).status_code == 404
