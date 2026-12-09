"""Exclusão da rodada durante o primeiro upload de uma gravação (RF-017, blueprint §5.3)."""

import asyncio
from collections.abc import AsyncIterator

import pytest_asyncio
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from app.adapters.db.models import PracticeAttempt, PracticeRound, User
from app.application.practice.history import delete_round
from app.application.practice.recording import save_recording
from tests.factories import make_practice_attempt, make_practice_round, make_term
from tests.fakes.audio_storage import InMemoryAudioStorage
from tests.fakes.clock import FakeClock

MP4 = b"\0\0\0\x18ftypM4A rest"


class _GatedStorage(InMemoryAudioStorage):
    """`save` espera o teste liberar: o upload fica parado com a tentativa travada."""

    def __init__(self) -> None:
        super().__init__()
        self.saving = asyncio.Event()
        self.release = asyncio.Event()

    async def save(self, key: str, data: bytes) -> None:
        self.saving.set()
        await self.release.wait()
        await super().save(key, data)


@pytest_asyncio.fixture
async def committed_attempt(engine: AsyncEngine) -> AsyncIterator[PracticeAttempt]:
    """Tentativa sem gravação, commitada de verdade (fora da transação com rollback)."""
    sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
    async with sessionmaker() as db:
        user = User(email="practice-concurrency@example.com", password_hash="x")
        db.add(user)
        await db.flush()
        term = await make_term(db, user, "give up")
        practice_round = await make_practice_round(db, user, [term])
        attempt = await make_practice_attempt(db, practice_round)
        await db.commit()
    try:
        yield attempt
    finally:
        async with sessionmaker() as db:
            await db.execute(delete(User).where(User.id == user.id))
            await db.commit()


async def test_delete_waits_for_first_upload_and_removes_its_file(
    engine: AsyncEngine, committed_attempt: PracticeAttempt, fake_clock: FakeClock
) -> None:
    sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
    storage = _GatedStorage()
    async with sessionmaker() as db:
        user_id = await db.scalar(
            select(PracticeRound.user_id).where(PracticeRound.id == committed_attempt.round_id)
        )
    assert user_id is not None

    async def _upload() -> None:
        async with sessionmaker() as db:
            await save_recording(
                db,
                storage,
                fake_clock,
                user_id=user_id,
                attempt_id=committed_attempt.id,
                content_type="audio/mp4",
                data=MP4,
            )

    async def _delete() -> None:
        async with sessionmaker() as db:
            await delete_round(db, storage, user_id=user_id, round_id=committed_attempt.round_id)

    upload = asyncio.create_task(_upload())
    await storage.saving.wait()  # o upload já travou a tentativa
    deletion = asyncio.create_task(_delete())
    await asyncio.sleep(0.2)  # a exclusão chega ao FOR UPDATE e espera
    storage.release.set()
    await asyncio.gather(upload, deletion)

    assert storage.files == {}
    async with sessionmaker() as db:
        remaining = await db.scalar(
            select(PracticeRound.id).where(PracticeRound.id == committed_attempt.round_id)
        )
    assert remaining is None
