from datetime import date, time

import pytest
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import (
    PushDevice,
    ReminderPreferences,
    ReminderSlot,
    User,
    UserSession,
)
from app.domain.reminders import NoticeKind, Slot
from tests.factories import (
    make_push_device,
    make_reminder_preferences,
    make_reminder_slot,
    make_user_session,
)

DAY = date(2026, 12, 26)


async def _user(db: AsyncSession, email: str = "reminders@example.com") -> User:
    user = User(email=email, password_hash="x")
    db.add(user)
    await db.flush()
    return user


async def test_preferences_defaults(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    preferences = ReminderPreferences(user_id=user.id)
    db_session.add(preferences)
    await db_session.flush()
    await db_session.refresh(preferences)

    assert preferences.enabled is False
    assert preferences.reminder_time == time(19)
    assert preferences.offers_count == 0
    assert preferences.activated_at is None


@pytest.mark.parametrize("reminder_time", [time(6), time(19, 30), time(21)])
async def test_accepts_reminder_times_in_range(
    db_session: AsyncSession, reminder_time: time
) -> None:
    user = await _user(db_session)
    await make_reminder_preferences(db_session, user, reminder_time=reminder_time)


@pytest.mark.parametrize(
    "reminder_time", [time(5, 30), time(19, 15), time(19, 0, 30), time(21, 30)]
)
async def test_rejects_invalid_reminder_times(
    db_session: AsyncSession, reminder_time: time
) -> None:
    user = await _user(db_session)
    with pytest.raises(IntegrityError, match="ck_reminder_preferences_reminder_time_valid"):
        await make_reminder_preferences(db_session, user, reminder_time=reminder_time)


@pytest.mark.parametrize("offers_count", [-1, 3])
async def test_rejects_offers_out_of_range(db_session: AsyncSession, offers_count: int) -> None:
    user = await _user(db_session)
    with pytest.raises(IntegrityError, match="ck_reminder_preferences_offers_count_range"):
        await make_reminder_preferences(db_session, user, offers_count=offers_count)


@pytest.mark.parametrize("missing", ["activated_at", "schedule_updated_at"])
async def test_enabled_requires_activation(db_session: AsyncSession, missing: str) -> None:
    user = await _user(db_session)
    with pytest.raises(IntegrityError, match="enabled_requires_activation"):
        await make_reminder_preferences(db_session, user, **{missing: None})  # type: ignore[arg-type]


async def test_one_slot_per_account_day_and_time(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    await make_reminder_slot(db_session, user, DAY)
    with pytest.raises(IntegrityError, match="uq_reminder_slots_user_id_day_slot"):
        await make_reminder_slot(db_session, user, DAY, kind=NoticeKind.STREAK)


async def test_one_notice_of_each_kind_per_day(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    await make_reminder_slot(db_session, user, DAY, kind=NoticeKind.STREAK)
    with pytest.raises(IntegrityError, match="uq_reminder_slots_user_id_day_kind"):
        await make_reminder_slot(db_session, user, DAY, slot=Slot.STREAK, kind=NoticeKind.STREAK)


async def test_skipped_slots_do_not_conflict_on_kind(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    await make_reminder_slot(db_session, user, DAY, kind=None)
    await make_reminder_slot(db_session, user, DAY, slot=Slot.STREAK, kind=None)


@pytest.mark.parametrize("missing", ["text_key", "variant"])
async def test_notice_columns_are_all_or_none(db_session: AsyncSession, missing: str) -> None:
    user = await _user(db_session)
    with pytest.raises(IntegrityError, match="ck_reminder_slots_notice_all_or_none"):
        await make_reminder_slot(db_session, user, DAY, **{missing: None})  # type: ignore[arg-type]


@pytest.mark.parametrize("column", ["slot", "kind"])
async def test_rejects_unknown_slot_and_kind(db_session: AsyncSession, column: str) -> None:
    user = await _user(db_session)
    await make_reminder_slot(db_session, user, DAY)
    with pytest.raises(IntegrityError, match=f"ck_reminder_slots_{column}"):
        await db_session.execute(update(ReminderSlot).values({column: "other"}))


@pytest.mark.parametrize("kind", list(NoticeKind))
async def test_accepts_every_notice_kind(db_session: AsyncSession, kind: NoticeKind) -> None:
    user = await _user(db_session)
    await make_reminder_slot(db_session, user, DAY, kind=kind)


async def test_endpoint_is_unique(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    first = await make_user_session(db_session, user)
    second = await make_user_session(db_session, user)
    await make_push_device(db_session, first, endpoint="https://push.example.com/a")
    with pytest.raises(IntegrityError, match="uq_push_devices_endpoint"):
        await make_push_device(db_session, second, endpoint="https://push.example.com/a")


async def test_deleting_the_session_removes_its_device(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    session = await make_user_session(db_session, user)
    await make_push_device(db_session, session)

    await db_session.execute(delete(UserSession).where(UserSession.id == session.id))

    assert await db_session.scalar(select(func.count()).select_from(PushDevice)) == 0


async def test_deleting_the_user_removes_everything(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    await make_reminder_preferences(db_session, user)
    await make_push_device(db_session, await make_user_session(db_session, user))
    await make_reminder_slot(db_session, user, DAY)

    await db_session.execute(delete(User).where(User.id == user.id))

    for model in (ReminderPreferences, PushDevice, ReminderSlot):
        assert await db_session.scalar(select(func.count()).select_from(model)) == 0
