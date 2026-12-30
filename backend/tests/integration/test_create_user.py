from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import User, UserLanguage, UserSettings
from app.application.auth.create_user import create_user
from app.application.auth.errors import UserAlreadyExists
from app.domain.auth import InvalidUserInput
from tests.fakes.clock import FakeClock
from tests.fakes.password_hasher import FakePasswordHasher

hasher = FakePasswordHasher()
clock = FakeClock(datetime(2026, 1, 1, tzinfo=UTC))


async def test_create_user_normalizes_email_and_hashes_password(db_session: AsyncSession) -> None:
    created = await create_user(
        db_session, hasher, clock, email=" New@Example.com ", password="12345678"
    )

    stored = await db_session.scalar(select(User).where(User.id == created.id))
    assert stored is not None
    assert stored.email == "new@example.com"
    assert stored.password_hash == "fake$12345678"


async def test_create_user_rejects_password_shorter_than_8(db_session: AsyncSession) -> None:
    with pytest.raises(InvalidUserInput):
        await create_user(db_session, hasher, clock, email="a@example.com", password="1234567")


@pytest.mark.parametrize("email", ["no-at-sign", "@example.com", "user@", "a@b@c"])
async def test_create_user_rejects_invalid_email(db_session: AsyncSession, email: str) -> None:
    with pytest.raises(InvalidUserInput):
        await create_user(db_session, hasher, clock, email=email, password="12345678")


async def test_create_user_rejects_duplicate_email(db_session: AsyncSession) -> None:
    await create_user(db_session, hasher, clock, email="dup@example.com", password="12345678")

    with pytest.raises(UserAlreadyExists):
        await create_user(db_session, hasher, clock, email="DUP@example.com", password="12345678")


async def test_create_user_creates_active_english_profile(db_session: AsyncSession) -> None:
    created = await create_user(
        db_session, hasher, clock, email="p@example.com", password="12345678"
    )

    rows = (
        await db_session.scalars(select(UserLanguage).where(UserLanguage.user_id == created.id))
    ).all()
    assert [
        (r.language, r.cefr_level, r.new_cards_per_day, r.reviews_per_day, r.active) for r in rows
    ] == [("en", "A1", 10, 100, True)]


async def test_create_user_writes_settings_with_the_default_limit(
    db_session: AsyncSession,
) -> None:
    created = await create_user(
        db_session, hasher, clock, email="s@example.com", password="12345678"
    )

    limits = (
        await db_session.scalars(
            select(UserSettings.daily_cost_limit_usd).where(UserSettings.user_id == created.id)
        )
    ).all()
    assert limits == [Decimal("0.20")]
