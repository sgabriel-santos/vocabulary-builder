import asyncio
import uuid
from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.adapters.db.models import Occurrence, Term, User
from app.application.languages.profile import start_first_language
from app.application.terms import save_from_portuguese as save_module
from app.application.terms.capture import capture_term
from app.application.terms.dto import SavedTerm, TermRef
from app.application.terms.save_from_portuguese import save_from_portuguese
from app.domain.enrichment import CefrLevel
from app.domain.languages import Language
from app.domain.terms import validate_capture
from tests.fakes.clock import FakeClock


@pytest_asyncio.fixture
async def committed_user(engine: AsyncEngine) -> AsyncIterator[User]:
    """Usuário commitado de verdade (fora da transação com rollback); removido no fim."""
    sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
    async with sessionmaker() as db:
        user = User(email="concurrency@example.com", password_hash="x")
        db.add(user)
        await db.commit()
    try:
        yield user
    finally:
        async with sessionmaker() as db:
            await db.execute(delete(User).where(User.id == user.id))
            await db.commit()


async def test_concurrent_capture_creates_single_term(
    engine: AsyncEngine, committed_user: User, fake_clock: FakeClock
) -> None:
    sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
    capture = validate_capture("Give up")

    async def _capture() -> bool:
        async with sessionmaker() as db:
            result = await capture_term(
                db,
                fake_clock,
                user_id=committed_user.id,
                language=Language.EN,
                capture=capture,
            )
            return result.created

    results = await asyncio.gather(_capture(), _capture())

    assert sorted(results) == [False, True]
    async with sessionmaker() as db:
        term_ids = list(await db.scalars(select(Term.id).where(Term.user_id == committed_user.id)))
        assert len(term_ids) == 1
        occurrences = await db.scalar(
            select(func.count()).select_from(Occurrence).where(Occurrence.term_id == term_ids[0])
        )
        assert occurrences == 2


async def test_concurrent_capture_appends_both_notes(
    engine: AsyncEngine, committed_user: User, fake_clock: FakeClock
) -> None:
    sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
    async with sessionmaker() as db:
        await capture_term(
            db,
            fake_clock,
            user_id=committed_user.id,
            language=Language.EN,
            capture=validate_capture("give up"),
        )

    async def _capture(notes: str) -> None:
        async with sessionmaker() as db:
            await capture_term(
                db,
                fake_clock,
                user_id=committed_user.id,
                language=Language.EN,
                capture=validate_capture("give up", notes=notes),
            )

    await asyncio.gather(_capture("a"), _capture("b"))

    async with sessionmaker() as db:
        notes = await db.scalar(select(Term.notes).where(Term.user_id == committed_user.id))
        assert notes in {"a\n\nb", "b\n\na"}


async def test_concurrent_saves_from_portuguese_create_one_term_and_one_occurrence(
    engine: AsyncEngine, committed_user: User, fake_clock: FakeClock
) -> None:
    sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
    async with sessionmaker() as db:
        start_first_language(db, fake_clock.now(), committed_user.id, Language.EN, CefrLevel.A1)
        await db.commit()

    async def _save() -> bool:
        async with sessionmaker() as db:
            result = await save_from_portuguese(
                db,
                fake_clock,
                user_id=committed_user.id,
                language=Language.EN,
                term="sleeve",
                source_text="manga",
                distinction=None,
            )
            return result.created

    results = await asyncio.gather(_save(), _save())

    assert sorted(results) == [False, True]
    async with sessionmaker() as db:
        [term_id] = await db.scalars(select(Term.id).where(Term.user_id == committed_user.id))
        occurrences = await db.scalar(
            select(func.count()).select_from(Occurrence).where(Occurrence.term_id == term_id)
        )
        assert occurrences == 1


async def _save_sleeve(db: AsyncSession, clock: FakeClock, user: User) -> SavedTerm:
    return await save_from_portuguese(
        db,
        clock,
        user_id=user.id,
        language=Language.EN,
        term="sleeve",
        source_text="manga",
        distinction=None,
    )


async def test_save_from_portuguese_recreates_term_deleted_after_the_conflict(
    engine: AsyncEngine,
    committed_user: User,
    fake_clock: FakeClock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
    async with sessionmaker() as db:
        start_first_language(db, fake_clock.now(), committed_user.id, Language.EN, CefrLevel.A1)
        await db.commit()
        first = await _save_sleeve(db, fake_clock, committed_user)

    real_find = save_module._find

    async def _delete_then_find(
        db: AsyncSession, user_id: uuid.UUID, language: Language, normalized: str
    ) -> TermRef | None:
        async with sessionmaker() as other:
            await other.execute(delete(Term).where(Term.id == first.term.id))
            await other.commit()
        return await real_find(db, user_id, language, normalized)

    monkeypatch.setattr(save_module, "_find", _delete_then_find)
    async with sessionmaker() as db:
        second = await _save_sleeve(db, fake_clock, committed_user)

    assert second.created
    assert second.term.id != first.term.id
    async with sessionmaker() as db:
        [term_id] = await db.scalars(select(Term.id).where(Term.user_id == committed_user.id))
        assert term_id == second.term.id
        [occurrence] = await db.scalars(select(Occurrence).where(Occurrence.term_id == term_id))
        assert occurrence.source_text_pt == "manga"


async def test_save_from_portuguese_gives_up_after_the_second_conflict(
    engine: AsyncEngine,
    committed_user: User,
    fake_clock: FakeClock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
    attempts = 0

    async def _always_conflicts(*args: object, **kwargs: object) -> None:
        nonlocal attempts
        attempts += 1

    monkeypatch.setattr(save_module, "insert_term", _always_conflicts)
    async with sessionmaker() as db:
        start_first_language(db, fake_clock.now(), committed_user.id, Language.EN, CefrLevel.A1)
        await db.commit()
        with pytest.raises(RuntimeError, match="vanished"):
            await _save_sleeve(db, fake_clock, committed_user)

    assert attempts == 2
