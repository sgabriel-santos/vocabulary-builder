"""Histórico, detalhe e exclusão de rodadas (RF-014, RF-015, RF-017, RN-014, RN-016)."""

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import structlog
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from structlog.testing import capture_logs

from app.adapters.db.models import PracticeAttempt, PracticeRound, PracticeRoundTerm, Term, User
from app.api.deps import audio_storage
from app.application.practice import history
from app.domain.audio import AudioStatus
from app.domain.practice import recording_key
from tests.factories import (
    evaluation_payload,
    make_audio_clip,
    make_practice_attempt,
    make_practice_round,
    make_term,
)
from tests.fakes.audio_storage import InMemoryAudioStorage

ROUNDS = "/api/v1/practice/rounds"
T0 = datetime(2026, 3, 1, 12, tzinfo=UTC)
MP4 = b"\0\0\0\x18ftypM4A rest"


@pytest.fixture
def fresh_logger(monkeypatch: pytest.MonkeyPatch) -> None:
    """O logger do módulo pode estar em cache do structlog, fora do alcance do `capture_logs`."""
    monkeypatch.setattr(history, "logger", structlog.get_logger(history.__name__))


@pytest.fixture
def storage(app: FastAPI, tmp_path: Path) -> InMemoryAudioStorage:
    storage = InMemoryAudioStorage(tmp_path)
    app.dependency_overrides[audio_storage] = lambda: storage
    return storage


def _iso(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


async def _round(
    db: AsyncSession, user: User, texts: list[str], *, at: datetime = T0
) -> tuple[PracticeRound, list[Term]]:
    terms = [await make_term(db, user, text) for text in texts]
    return await make_practice_round(db, user, terms, created_at=at), terms


async def _with_recording(
    db: AsyncSession, practice_round: PracticeRound, user: User, storage: InMemoryAudioStorage
) -> PracticeAttempt:
    recording_id = uuid.uuid7()
    attempt = await make_practice_attempt(
        db,
        practice_round,
        recording_id=recording_id,
        recording_mime_type="audio/mp4",
        recording_size_bytes=len(MP4),
        recorded_at=T0,
    )
    await storage.save(recording_key(user.id, recording_id, "audio/mp4"), MP4)
    return attempt


async def _count(db: AsyncSession, model: type) -> int:
    return await db.scalar(select(func.count()).select_from(model)) or 0


# --- lista (RF-014) ---


async def test_list_requires_session(client: AsyncClient) -> None:
    assert (await client.get(ROUNDS)).status_code == 401


async def test_list_is_empty_without_rounds(auth_client: AsyncClient) -> None:
    response = await auth_client.get(ROUNDS)

    assert response.status_code == 200
    assert response.json() == {"items": [], "total": 0}


async def test_list_shows_newest_first_with_last_attempt_and_count(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    older, _ = await _round(db_session, user, ["give up", "grumpy"], at=T0)
    await make_practice_attempt(db_session, older, text="Old one", term_count=2, created_at=T0)
    newer, [bail_out] = await _round(db_session, user, ["bail out"], at=T0 + timedelta(days=1))
    await make_practice_attempt(db_session, newer, text="First", created_at=T0 + timedelta(days=1))
    await make_practice_attempt(
        db_session,
        newer,
        text="Second",
        created_at=T0 + timedelta(days=1, minutes=5),
        naturalness="forced",
    )

    response = await auth_client.get(ROUNDS)

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    first, second = body["items"]
    assert first["id"] == str(newer.id)
    assert first["created_at"] == _iso(T0 + timedelta(days=1))
    assert first["terms"] == [{"position": 1, "term_id": str(bail_out.id), "text": "bail out"}]
    assert first["last_attempt"] == {"text": "Second", "naturalness": "forced"}
    assert first["attempt_count"] == 2
    assert second["id"] == str(older.id)
    assert [t["text"] for t in second["terms"]] == ["give up", "grumpy"]
    assert second["last_attempt"] == {"text": "Old one", "naturalness": "natural"}
    assert second["attempt_count"] == 1


async def test_list_paginates(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    rounds = []
    for n in range(3):
        practice_round, _ = await _round(db_session, user, [f"term {n}"], at=T0 + timedelta(n))
        await make_practice_attempt(db_session, practice_round, text=f"text {n}")
        rounds.append(practice_round)

    response = await auth_client.get(ROUNDS, params={"limit": 2, "offset": 1})

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 3
    assert [item["id"] for item in body["items"]] == [str(rounds[1].id), str(rounds[0].id)]


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 51}, {"offset": -1}])
async def test_list_rejects_invalid_paging(
    auth_client: AsyncClient, params: dict[str, int]
) -> None:
    assert (await auth_client.get(ROUNDS, params=params)).status_code == 422


async def test_list_hides_rounds_of_other_users(
    auth_client: AsyncClient, db_session: AsyncSession, other_user: User
) -> None:
    practice_round, _ = await _round(db_session, other_user, ["give up"])
    await make_practice_attempt(db_session, practice_round)

    assert (await auth_client.get(ROUNDS)).json() == {"items": [], "total": 0}


async def test_list_keeps_text_of_deleted_term(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    practice_round, [term] = await _round(db_session, user, ["give up"])
    await make_practice_attempt(db_session, practice_round)
    await db_session.execute(delete(Term).where(Term.id == term.id))

    [item] = (await auth_client.get(ROUNDS)).json()["items"]

    assert item["terms"] == [{"position": 1, "term_id": None, "text": "give up"}]


# --- detalhe (RF-015) ---


async def test_detail_lists_attempts_in_order_with_audio_and_recording(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    storage: InMemoryAudioStorage,
) -> None:
    practice_round, terms = await _round(db_session, user, ["give up", "grumpy"])
    first = await make_practice_attempt(
        db_session,
        practice_round,
        text="I gived up",
        term_count=2,
        created_at=T0,
        evaluation=evaluation_payload(2, suggested_text="I gave up."),
        suggested_text="I gave up.",
    )
    clip = await make_audio_clip(db_session, user, "I gave up.", status=AudioStatus.READY)
    second = await _with_recording(db_session, practice_round, user, storage)
    second.created_at = T0 + timedelta(minutes=1)
    second.evaluation = evaluation_payload(2)
    await db_session.flush()

    response = await auth_client.get(f"{ROUNDS}/{practice_round.id}")

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == str(practice_round.id)
    assert body["created_at"] == _iso(T0)
    assert body["terms"] == [
        {"position": 1, "term_id": str(terms[0].id), "text": "give up"},
        {"position": 2, "term_id": str(terms[1].id), "text": "grumpy"},
    ]
    a1, a2 = body["attempts"]
    assert (a1["id"], a2["id"]) == (str(first.id), str(second.id))
    assert a1["text"] == "I gived up"
    assert a1["evaluation"]["suggested_text"] == "I gave up."
    assert [(t["term"], t["term_text"], t["verdict"]) for t in a1["evaluation"]["terms"]] == [
        (1, "give up", "good"),
        (2, "grumpy", "good"),
    ]
    assert a1["evaluation"]["comment_pt"] == "Muito bom."
    assert a1["suggested_audio"] == {"status": "ready", "clip_id": str(clip.id)}
    assert a1["recording"] is None
    # Sem clip ainda: aparece como "gerando" (o worker o cria na reconciliação).
    assert a2["suggested_audio"] == {"status": "generating", "clip_id": None}
    assert a2["recording"] == {
        "recording_id": str(second.recording_id),
        "mime_type": "audio/mp4",
        "recorded_at": _iso(T0),
    }


async def test_detail_of_missing_round_is_404(auth_client: AsyncClient) -> None:
    response = await auth_client.get(f"{ROUNDS}/{uuid.uuid4()}")

    assert response.status_code == 404
    assert response.json() == {"detail": {"code": "practice_round_not_found"}}


async def test_detail_of_other_users_round_is_404(
    auth_client: AsyncClient, db_session: AsyncSession, other_user: User
) -> None:
    practice_round, _ = await _round(db_session, other_user, ["give up"])
    await make_practice_attempt(db_session, practice_round)

    response = await auth_client.get(f"{ROUNDS}/{practice_round.id}")

    assert response.status_code == 404


async def test_detail_keeps_text_of_deleted_term_without_link(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    practice_round, [term] = await _round(db_session, user, ["give up"])
    await make_practice_attempt(db_session, practice_round)
    await db_session.execute(delete(Term).where(Term.id == term.id))

    body = (await auth_client.get(f"{ROUNDS}/{practice_round.id}")).json()

    assert body["terms"] == [{"position": 1, "term_id": None, "text": "give up"}]
    assert body["attempts"][0]["evaluation"]["terms"][0]["term_text"] == "give up"


async def test_detail_requires_session(client: AsyncClient) -> None:
    assert (await client.get(f"{ROUNDS}/{uuid.uuid4()}")).status_code == 401


# --- exclusão (RF-017) ---


@pytest.mark.usefixtures("fresh_logger")
async def test_delete_removes_round_attempts_and_recordings(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    storage: InMemoryAudioStorage,
) -> None:
    practice_round, [term] = await _round(db_session, user, ["give up"])
    await _with_recording(db_session, practice_round, user, storage)
    await _with_recording(db_session, practice_round, user, storage)
    await make_practice_attempt(db_session, practice_round)
    kept, _ = await _round(db_session, user, ["grumpy"])
    kept_attempt = await _with_recording(db_session, kept, user, storage)
    assert len(storage.files) == 3

    with capture_logs() as logs:
        response = await auth_client.delete(f"{ROUNDS}/{practice_round.id}")

    assert response.status_code == 204
    assert await _count(db_session, PracticeRound) == 1
    assert await _count(db_session, PracticeRoundTerm) == 1
    assert await _count(db_session, PracticeAttempt) == 1
    assert list(storage.files) == [
        recording_key(user.id, kept_attempt.recording_id, "audio/mp4")  # type: ignore[arg-type]
    ]
    assert await db_session.scalar(select(Term.id).where(Term.id == term.id)) == term.id
    [event] = [e for e in logs if e["event"] == "practice_round_deleted"]
    assert event["recordings"] == 2


@pytest.mark.usefixtures("fresh_logger")
async def test_delete_succeeds_when_removing_a_file_fails(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    storage: InMemoryAudioStorage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    practice_round, _ = await _round(db_session, user, ["give up"])
    await _with_recording(db_session, practice_round, user, storage)

    async def failing_delete(key: str) -> None:
        raise OSError("disk")

    monkeypatch.setattr(storage, "delete", failing_delete)

    with capture_logs() as logs:
        response = await auth_client.delete(f"{ROUNDS}/{practice_round.id}")

    assert response.status_code == 204
    assert await _count(db_session, PracticeRound) == 0
    assert any(e["event"] == "practice_recording_delete_failed" for e in logs)


async def test_delete_of_other_users_round_is_404(
    auth_client: AsyncClient, db_session: AsyncSession, other_user: User
) -> None:
    practice_round, _ = await _round(db_session, other_user, ["give up"])
    await make_practice_attempt(db_session, practice_round)

    response = await auth_client.delete(f"{ROUNDS}/{practice_round.id}")

    assert response.status_code == 404
    assert response.json() == {"detail": {"code": "practice_round_not_found"}}
    assert await _count(db_session, PracticeRound) == 1


async def test_delete_of_missing_round_is_404(auth_client: AsyncClient) -> None:
    assert (await auth_client.delete(f"{ROUNDS}/{uuid.uuid4()}")).status_code == 404


async def test_delete_requires_session(client: AsyncClient) -> None:
    assert (await client.delete(f"{ROUNDS}/{uuid.uuid4()}")).status_code == 401
