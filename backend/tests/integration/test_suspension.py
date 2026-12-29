"""Efeitos da suspensão fora da API: sessões, aparelhos e lembretes (RF-012, RN-012)."""

from datetime import date, datetime, time, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import PushDevice, ReminderSlot, User, UserSession
from app.application.accounts.suspend import reactivate_account, suspend_account
from app.application.auth.resolve_session import resolve_session
from app.application.reminders.dispatch import ReminderDispatcher
from app.domain.auth import hash_session_token
from app.domain.enrichment import BUSINESS_TZ
from app.domain.reminders import NoticeKind
from tests.factories import (
    make_push_device,
    make_reminder_preferences,
    make_user_language,
    make_user_session,
    single_session_factory,
)
from tests.fakes.clock import FakeClock
from tests.fakes.push import FakePushSender

NOW = datetime.combine(date(2026, 1, 15), time(19), tzinfo=BUSINESS_TZ)
YESTERDAY = NOW - timedelta(days=1)


async def _account(db: AsyncSession, email: str = "suspend@example.com") -> User:
    user = User(email=email, password_hash="x")
    db.add(user)
    await db.flush()
    await make_reminder_preferences(db, user, activated_at=YESTERDAY, schedule_updated_at=YESTERDAY)
    await make_push_device(db, await make_user_session(db, user, created_at=YESTERDAY))
    return user


async def _count(db: AsyncSession, model: type[UserSession | PushDevice | ReminderSlot]) -> int:
    return await db.scalar(select(func.count()).select_from(model)) or 0


async def test_suspending_ends_sessions_and_devices_and_keeps_the_first_date(
    db_session: AsyncSession,
) -> None:
    user = await _account(db_session)
    clock = FakeClock(NOW)

    assert await suspend_account(db_session, clock, " Suspend@Example.com ")
    assert (await _count(db_session, UserSession), await _count(db_session, PushDevice)) == (0, 0)

    clock.advance(timedelta(days=1))
    assert not await suspend_account(db_session, clock, user.email)
    await db_session.refresh(user)
    assert user.suspended_at == NOW


async def test_session_created_after_the_suspension_is_not_valid(db_session: AsyncSession) -> None:
    user = await _account(db_session)
    clock = FakeClock(NOW)
    await suspend_account(db_session, clock, user.email)
    session = await make_user_session(db_session, user, created_at=NOW)
    session.token_hash = hash_session_token("late-login")
    await db_session.flush()

    ttl = timedelta(days=60)
    assert await resolve_session(db_session, clock, token="late-login", ttl=ttl) is None

    assert await reactivate_account(db_session, clock, user.email)
    assert await _count(db_session, UserSession) == 0


async def test_reactivating_an_active_account_keeps_its_sessions(db_session: AsyncSession) -> None:
    user = await _account(db_session)

    assert not await reactivate_account(db_session, FakeClock(NOW), user.email)
    assert await _count(db_session, UserSession) == 1


async def _reminder_account(db: AsyncSession, email: str) -> tuple[User, str]:
    """Conta que o dispatcher consegue avisar: com idioma ativo, além do aparelho."""
    user = await _account(db, email)
    await make_user_language(db, user)
    endpoint = await db.scalar(
        select(PushDevice.endpoint)
        .join(UserSession, UserSession.id == PushDevice.session_id)
        .where(UserSession.user_id == user.id)
    )
    assert endpoint is not None
    return user, endpoint


async def _slots(db: AsyncSession, user: User) -> list[str | None]:
    """O tipo de aviso de cada horário decidido; None é a decisão de não avisar."""
    return list(await db.scalars(select(ReminderSlot.kind).where(ReminderSlot.user_id == user.id)))


async def test_no_reminder_while_suspended_nor_a_late_one_after(db_session: AsyncSession) -> None:
    user, _ = await _reminder_account(db_session, "suspend@example.com")
    control, control_endpoint = await _reminder_account(db_session, "control@example.com")
    clock = FakeClock(NOW)
    sender = FakePushSender()
    dispatcher = ReminderDispatcher(single_session_factory(db_session), sender, clock)
    # Suspensa sem apagar o aparelho: quem barra é o filtro dos horários.
    user.suspended_at = NOW
    await db_session.flush()

    await dispatcher.tick()
    assert [sent.target.endpoint for sent in sender.sent] == [control_endpoint]
    assert await _slots(db_session, control) == [NoticeKind.FIRST_WORD.value]
    assert await _slots(db_session, user) == []

    await suspend_account(db_session, clock, user.email)
    await reactivate_account(db_session, clock, user.email)
    clock.advance(timedelta(minutes=1))
    await dispatcher.tick()
    assert await _slots(db_session, user) == [None]

    await make_push_device(db_session, await make_user_session(db_session, user, created_at=NOW))
    clock.advance(timedelta(minutes=1))
    await dispatcher.tick()
    assert [sent.target.endpoint for sent in sender.sent] == [control_endpoint]


@pytest.mark.parametrize("moment", [time(19, 10), time(21, 40)], ids=["reminder", "streak"])
async def test_device_registered_right_after_reactivating_gets_no_late_reminder(
    db_session: AsyncSession, moment: time
) -> None:
    user, _ = await _reminder_account(db_session, "suspend@example.com")
    clock = FakeClock(datetime.combine(NOW.date(), moment, tzinfo=BUSINESS_TZ))
    sender = FakePushSender()
    dispatcher = ReminderDispatcher(single_session_factory(db_session), sender, clock)
    await suspend_account(db_session, clock, user.email)

    await reactivate_account(db_session, clock, user.email)
    assert await _slots(db_session, user) == [None]
    await make_push_device(
        db_session, await make_user_session(db_session, user, created_at=clock.now())
    )
    await dispatcher.tick()

    assert sender.sent == []
