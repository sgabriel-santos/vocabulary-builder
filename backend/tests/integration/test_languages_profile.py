import asyncio
from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.adapters.db.models import User, UserLanguage
from app.application.languages.errors import LanguageAlreadyStudied, LanguageNotStudied
from app.application.languages.profile import (
    add_language,
    get_active_language,
    language_settings,
    studying_languages,
    switch_language,
)
from app.domain.enrichment import CefrLevel
from app.domain.languages import Language, LanguageSettings
from tests.factories import make_user_language
from tests.fakes.clock import FakeClock


@pytest_asyncio.fixture
async def user(db_session: AsyncSession) -> User:
    user = User(email="profile@example.com", password_hash="x")
    db_session.add(user)
    await db_session.flush()
    return user


async def _active(db: AsyncSession, user_id: object) -> list[str]:
    rows = await db.scalars(
        select(UserLanguage.language)
        .where(UserLanguage.user_id == user_id, UserLanguage.active)
        .execution_options(populate_existing=True)
    )
    return list(rows)


async def test_get_active_language_returns_the_active_one(
    db_session: AsyncSession, user: User
) -> None:
    await make_user_language(db_session, user, Language.EN, active=False)
    await make_user_language(db_session, user, Language.KO)

    assert await get_active_language(db_session, user.id) is Language.KO


async def test_get_active_language_without_active_row_raises(
    db_session: AsyncSession, user: User
) -> None:
    with pytest.raises(RuntimeError):
        await get_active_language(db_session, user.id)


async def test_add_language_creates_active_row_with_defaults(
    db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    await make_user_language(db_session, user, Language.EN)

    await add_language(db_session, fake_clock, user.id, Language.KO, CefrLevel.A2)

    assert await _active(db_session, user.id) == ["ko"]
    assert await language_settings(db_session, user.id, Language.KO) == LanguageSettings(
        CefrLevel.A2, 10, 100
    )
    assert await studying_languages(db_session, user.id) == [Language.EN, Language.KO]


async def test_add_language_twice_raises(
    db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    await make_user_language(db_session, user, Language.EN)

    with pytest.raises(LanguageAlreadyStudied):
        await add_language(db_session, fake_clock, user.id, Language.EN, CefrLevel.B1)


async def test_switch_language_changes_active(
    db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    await make_user_language(db_session, user, Language.EN, active=False)
    await make_user_language(db_session, user, Language.KO)

    await switch_language(db_session, fake_clock, user.id, Language.EN)

    assert await _active(db_session, user.id) == ["en"]


async def test_switch_to_active_language_keeps_it(
    db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    await make_user_language(db_session, user, Language.EN)

    await switch_language(db_session, fake_clock, user.id, Language.EN)

    assert await _active(db_session, user.id) == ["en"]


async def test_switch_to_language_outside_profile_raises(
    db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    await make_user_language(db_session, user, Language.EN)

    with pytest.raises(LanguageNotStudied):
        await switch_language(db_session, fake_clock, user.id, Language.KO)


async def test_language_settings_without_row_returns_defaults(
    db_session: AsyncSession, user: User
) -> None:
    assert await language_settings(db_session, user.id, Language.KO) == LanguageSettings(
        CefrLevel.A1, 10, 100
    )


@pytest_asyncio.fixture
async def committed_user(engine: AsyncEngine, fake_clock: FakeClock) -> AsyncIterator[User]:
    sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
    async with sessionmaker() as db:
        user = User(email="profile-concurrency@example.com", password_hash="x")
        db.add(user)
        await db.flush()
        await make_user_language(db, user, Language.EN)
        await make_user_language(db, user, Language.KO, active=False)
        await db.commit()
    try:
        yield user
    finally:
        async with sessionmaker() as db:
            await db.execute(delete(User).where(User.id == user.id))
            await db.commit()


async def test_concurrent_switches_leave_exactly_one_active(
    engine: AsyncEngine, committed_user: User, fake_clock: FakeClock
) -> None:
    sessionmaker = async_sessionmaker(engine, expire_on_commit=False)

    async def switch(language: Language) -> None:
        async with sessionmaker() as db:
            await switch_language(db, fake_clock, committed_user.id, language)

    await asyncio.gather(switch(Language.KO), switch(Language.EN), switch(Language.KO))

    async with sessionmaker() as db:
        assert len(await _active(db, committed_user.id)) == 1
