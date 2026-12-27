"""Decisão, reserva e envio dos avisos (RF-005 a RF-008, RN-001, RN-002, RN-013 a RN-015)."""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
import pytest_asyncio
import structlog
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker
from structlog.testing import capture_logs

from app.adapters.db.models import (
    PushDevice,
    ReminderPreferences,
    ReminderSlot,
    User,
    UserLanguage,
    UserSession,
)
from app.application.progress.record import record_activity, release_activity
from app.application.reminders import dispatch
from app.application.reminders.dispatch import ReminderDispatcher, claim_slot
from app.application.reminders.state import load_account_state
from app.application.time_zone import report_time_zone
from app.domain.enrichment import BUSINESS_TZ
from app.domain.languages import Language
from app.domain.push import PushOutcome, PushResult
from app.domain.reminders import NoticeKind, ReminderSchedule, Slot
from app.domain.time_zones import DeviceKind
from tests.factories import (
    make_card,
    make_card_in_tier,
    make_enrichment,
    make_push_device,
    make_reminder_preferences,
    make_study_day,
    make_term,
    make_user_language,
    make_user_session,
    single_session_factory,
)
from tests.fakes.clock import FakeClock
from tests.fakes.push import FakePushSender

TODAY = date(2026, 1, 15)
MANAUS = "America/Manaus"  # UTC-4: 19h lá são 20h em Brasília
RETRY = PushResult(PushOutcome.RETRY, status_code=429)


def _at(hour: int, minute: int = 0, second: int = 0) -> datetime:
    return datetime.combine(TODAY, time(hour, minute, second), tzinfo=BUSINESS_TZ)


YESTERDAY = _at(12) - timedelta(days=1)


@dataclass
class _Account:
    user: User
    session: UserSession
    device: PushDevice


async def _make_account(
    db: AsyncSession,
    email: str = "reminders@example.com",
    *,
    with_term: bool = True,
    **preferences: Any,
) -> _Account:
    """Conta ligada às 19h, com um aparelho e um termo com cartão novo adicionado ontem."""
    user = User(email=email, password_hash="x")
    db.add(user)
    await db.flush()
    await make_user_language(db, user)
    session = await make_user_session(db, user)
    device = await make_push_device(db, session)
    await make_reminder_preferences(
        db, user, **{"activated_at": YESTERDAY, "schedule_updated_at": YESTERDAY, **preferences}
    )
    if with_term:
        term = await make_term(db, user, "give up", created_at=YESTERDAY)
        await make_enrichment(db, term)
        await make_card(db, term)
    return _Account(user, session, device)


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock(_at(19))


@pytest.fixture
def sender() -> FakePushSender:
    return FakePushSender()


@pytest.fixture
def dispatcher(
    db_session: AsyncSession, sender: FakePushSender, clock: FakeClock
) -> ReminderDispatcher:
    return ReminderDispatcher(single_session_factory(db_session), sender, clock)


async def _slots(db: AsyncSession, user: User) -> list[ReminderSlot]:
    rows = await db.scalars(
        select(ReminderSlot)
        .where(ReminderSlot.user_id == user.id)
        .order_by(ReminderSlot.day, ReminderSlot.slot)
    )
    return list(rows)


async def test_sends_daily_reminder_once_and_survives_restart(
    db_session: AsyncSession,
    dispatcher: ReminderDispatcher,
    sender: FakePushSender,
    clock: FakeClock,
) -> None:
    account = await _make_account(db_session)

    await dispatcher.tick()
    clock.advance(timedelta(seconds=30))
    await dispatcher.tick()
    await ReminderDispatcher(single_session_factory(db_session), sender, clock).tick()

    (push,) = sender.sent
    assert push.message.url == "/review"
    assert push.message.title == "1 cartão esperando por você"
    assert push.ttl_seconds == 150 * 60  # vale até as 21h30
    (row,) = await _slots(db_session, account.user)
    assert (row.day, row.slot, row.kind, row.text_key, row.variant) == (
        TODAY,
        "reminder",
        "daily",
        "daily_cards",
        0,
    )


async def test_variant_rotates_between_days(
    db_session: AsyncSession,
    dispatcher: ReminderDispatcher,
    sender: FakePushSender,
    clock: FakeClock,
) -> None:
    account = await _make_account(db_session)

    await dispatcher.tick()
    clock.advance(timedelta(days=1))
    await dispatcher.tick()

    assert [row.variant for row in await _slots(db_session, account.user)] == [0, 1]
    assert sender.sent[0].message != sender.sent[1].message


async def test_undone_grade_before_the_time_brings_the_reminder_back(
    db_session: AsyncSession, dispatcher: ReminderDispatcher, sender: FakePushSender
) -> None:
    account = await _make_account(db_session)
    await record_activity(db_session, account.user.id, _at(10).date())
    await release_activity(db_session, account.user.id, _at(10).date())

    await dispatcher.tick()

    assert len(sender.sent) == 1


async def test_undone_grade_after_the_decision_sends_nothing(
    db_session: AsyncSession,
    dispatcher: ReminderDispatcher,
    sender: FakePushSender,
    clock: FakeClock,
) -> None:
    account = await _make_account(db_session)
    await record_activity(db_session, account.user.id, _at(10).date())

    await dispatcher.tick()
    await release_activity(db_session, account.user.id, _at(10).date())
    clock.advance(timedelta(minutes=20))
    await dispatcher.tick()

    assert sender.sent == []
    (row,) = await _slots(db_session, account.user)
    assert (row.kind, row.text_key, row.variant) == (None, None, None)


async def test_account_without_device_records_the_slot_and_sends_nothing(
    db_session: AsyncSession, dispatcher: ReminderDispatcher, sender: FakePushSender
) -> None:
    account = await _make_account(db_session)
    await db_session.delete(account.device)
    await db_session.flush()

    await dispatcher.tick()
    await make_push_device(db_session, account.session)  # ativar depois não dispara o atrasado
    await dispatcher.tick()

    assert sender.sent == []
    assert [row.kind for row in await _slots(db_session, account.user)] == [None]


async def test_disabled_account_is_ignored(
    db_session: AsyncSession, dispatcher: ReminderDispatcher, sender: FakePushSender
) -> None:
    account = await _make_account(db_session, enabled=False)

    await dispatcher.tick()

    assert sender.sent == []
    assert await _slots(db_session, account.user) == []


async def test_streak_notice_at_night(
    db_session: AsyncSession,
    dispatcher: ReminderDispatcher,
    sender: FakePushSender,
    clock: FakeClock,
) -> None:
    account = await _make_account(db_session)
    for days_ago in (1, 2):
        await make_study_day(db_session, account.user, TODAY - timedelta(days=days_ago))

    await dispatcher.tick()
    clock.advance(timedelta(hours=2, minutes=30))
    await dispatcher.tick()

    assert [row.kind for row in await _slots(db_session, account.user)] == ["daily", "streak"]
    assert sender.sent[1].ttl_seconds == 150 * 60  # até o fim do dia


async def test_late_reminder_in_danger_sends_a_single_streak_notice(
    db_session: AsyncSession,
    dispatcher: ReminderDispatcher,
    sender: FakePushSender,
    clock: FakeClock,
) -> None:
    account = await _make_account(db_session, reminder_time=time(20))
    for days_ago in (1, 2):
        await make_study_day(db_session, account.user, TODAY - timedelta(days=days_ago))

    clock.advance(timedelta(hours=1))  # 20h
    await dispatcher.tick()
    state = await load_account_state(
        db_session,
        account.user.id,
        ReminderSchedule(time(20), YESTERDAY, YESTERDAY, BUSINESS_TZ, None),
        clock.now(),
    )
    clock.advance(timedelta(hours=1, minutes=30))
    await dispatcher.tick()

    assert state.kinds_today == {NoticeKind.STREAK}
    assert len(sender.sent) == 1
    assert [(row.slot, row.kind) for row in await _slots(db_session, account.user)] == [
        ("reminder", "streak"),
        ("streak", None),
    ]


async def test_account_without_terms_is_invited_on_the_first_and_third_day(
    db_session: AsyncSession,
    dispatcher: ReminderDispatcher,
    sender: FakePushSender,
    clock: FakeClock,
) -> None:
    account = await _make_account(db_session, with_term=False)

    for _ in range(3):
        await dispatcher.tick()
        clock.advance(timedelta(days=1))

    assert [row.kind for row in await _slots(db_session, account.user)] == [
        "first_word",
        None,
        "first_word",
    ]
    assert [push.message.url for push in sender.sent] == ["/capture", "/capture"]

    # 4º dia, fora da sequência: reativar recomeça a contagem.
    reactivated_at = clock.now() - timedelta(hours=1)
    await db_session.execute(
        update(ReminderPreferences)
        .where(ReminderPreferences.user_id == account.user.id)
        .values(activated_at=reactivated_at, schedule_updated_at=reactivated_at)
    )
    await dispatcher.tick()

    assert len(sender.sent) == 3
    assert (await _slots(db_session, account.user))[-1].kind == "first_word"


@pytest.mark.parametrize(("days_away", "kind"), [(3, "comeback"), (4, None)])
async def test_absence_is_counted_from_the_last_study_day(
    db_session: AsyncSession,
    dispatcher: ReminderDispatcher,
    sender: FakePushSender,
    days_away: int,
    kind: str | None,
) -> None:
    long_ago = _at(12) - timedelta(days=10)
    account = await _make_account(
        db_session, activated_at=long_ago, schedule_updated_at=long_ago, with_term=False
    )
    await make_term(db_session, account.user, "give up", created_at=long_ago)
    await make_study_day(db_session, account.user, TODAY - timedelta(days=days_away))

    await dispatcher.tick()

    assert [row.kind for row in await _slots(db_session, account.user)] == [kind]
    assert len(sender.sent) == (0 if kind is None else 1)


async def test_without_cards_due_the_reminder_leads_to_practice(
    db_session: AsyncSession, dispatcher: ReminderDispatcher, sender: FakePushSender
) -> None:
    account = await _make_account(db_session, with_term=False)
    term = await make_term(db_session, account.user, "give up", created_at=YESTERDAY)
    await make_enrichment(db_session, term)
    await make_card_in_tier(db_session, term, 1, due_at=_at(19) + timedelta(days=10))

    await dispatcher.tick()

    (push,) = sender.sent
    assert push.message.url == "/practice"
    (row,) = await _slots(db_session, account.user)
    assert (row.kind, row.text_key) == ("daily", "daily_practice")


async def test_korean_course_without_terms_gets_the_generic_reminder(
    db_session: AsyncSession, dispatcher: ReminderDispatcher, sender: FakePushSender
) -> None:
    account = await _make_account(db_session)
    for code, active in ((Language.EN, False), (Language.KO, True)):
        if code is Language.KO:
            await make_user_language(db_session, account.user, Language.KO, active=False)
        await db_session.execute(
            update(UserLanguage)
            .where(UserLanguage.user_id == account.user.id, UserLanguage.language == code.value)
            .values(active=active)
        )

    await dispatcher.tick()

    (push,) = sender.sent
    assert push.message.url == "/"
    assert "coreano" in push.message.title


@pytest.mark.parametrize("status", [429, 503])
async def test_retries_after_certain_refusal(
    db_session: AsyncSession,
    dispatcher: ReminderDispatcher,
    sender: FakePushSender,
    clock: FakeClock,
    status: int,
) -> None:
    await _make_account(db_session)
    sender.add(PushResult(PushOutcome.RETRY, status, retry_after=timedelta(minutes=5)))

    await dispatcher.tick()
    clock.advance(timedelta(minutes=4, seconds=59))
    await dispatcher.tick()
    assert len(sender.sent) == 1
    clock.advance(timedelta(seconds=1))
    await dispatcher.tick()
    await dispatcher.tick()

    assert len(sender.sent) == 2
    assert sender.sent[1].ttl_seconds == sender.sent[0].ttl_seconds - 300


async def _study(db: AsyncSession, account: _Account) -> None:
    await record_activity(db, account.user.id, _at(19, 0, 30).date())


async def _disable(db: AsyncSession, account: _Account) -> None:
    await db.execute(
        update(ReminderPreferences)
        .where(ReminderPreferences.user_id == account.user.id)
        .values(enabled=False)
    )


async def _logout(db: AsyncSession, account: _Account) -> None:
    await db.execute(delete(UserSession).where(UserSession.id == account.session.id))


async def _switch_account(db: AsyncSession, account: _Account) -> None:
    endpoint = account.device.endpoint
    await db.execute(delete(PushDevice).where(PushDevice.endpoint == endpoint))
    other = await _make_account(db, "other@example.com", enabled=False)
    await db.execute(delete(PushDevice).where(PushDevice.session_id == other.session.id))
    await make_push_device(db, other.session, endpoint=endpoint)


async def _move_device_to_other_account(db: AsyncSession, account: _Account) -> None:
    other = await _make_account(db, "other@example.com", enabled=False)
    await db.execute(
        update(UserSession)
        .where(UserSession.id == account.session.id)
        .values(user_id=other.user.id)
    )


@pytest.mark.parametrize(
    "change", [_study, _disable, _logout, _switch_account, _move_device_to_other_account]
)
async def test_retry_is_cancelled_when_the_notice_no_longer_applies(
    db_session: AsyncSession,
    dispatcher: ReminderDispatcher,
    sender: FakePushSender,
    clock: FakeClock,
    change: Callable[[AsyncSession, _Account], Awaitable[None]],
) -> None:
    account = await _make_account(db_session)
    sender.add(RETRY)

    await dispatcher.tick()
    await change(db_session, account)
    clock.advance(timedelta(minutes=1))
    await dispatcher.tick()

    assert len(sender.sent) == 1


async def test_retry_that_does_not_fit_the_tolerance_is_dropped(
    db_session: AsyncSession,
    dispatcher: ReminderDispatcher,
    sender: FakePushSender,
    clock: FakeClock,
) -> None:
    await _make_account(db_session)
    sender.add(PushResult(PushOutcome.RETRY, 429, retry_after=timedelta(hours=1)))

    await dispatcher.tick()
    clock.advance(timedelta(hours=1))
    await dispatcher.tick()

    assert len(sender.sent) == 1


async def test_pending_retry_expires_with_the_tolerance(
    db_session: AsyncSession,
    dispatcher: ReminderDispatcher,
    sender: FakePushSender,
    clock: FakeClock,
) -> None:
    await _make_account(db_session)
    sender.add(RETRY)

    await dispatcher.tick()
    clock.advance(timedelta(hours=1))  # o worker ficou parado
    await dispatcher.tick()

    assert len(sender.sent) == 1


async def test_uncertain_result_is_not_repeated(
    db_session: AsyncSession,
    dispatcher: ReminderDispatcher,
    sender: FakePushSender,
    clock: FakeClock,
) -> None:
    await _make_account(db_session)
    sender.add(PushResult(PushOutcome.UNCERTAIN))

    await dispatcher.tick()
    clock.advance(timedelta(minutes=2))
    await dispatcher.tick()

    assert len(sender.sent) == 1


async def test_gone_removes_only_that_device(
    db_session: AsyncSession, dispatcher: ReminderDispatcher, sender: FakePushSender
) -> None:
    account = await _make_account(db_session)
    second = await make_push_device(db_session, await make_user_session(db_session, account.user))
    sender.add(PushResult(PushOutcome.GONE, 410))

    await dispatcher.tick()

    remaining = (await db_session.scalars(select(PushDevice.endpoint))).all()
    assert len(sender.sent) == 2
    assert remaining == [sender.sent[1].target.endpoint]
    assert {p.target.endpoint for p in sender.sent} == {account.device.endpoint, second.endpoint}


async def test_retries_only_the_refused_device(
    db_session: AsyncSession,
    dispatcher: ReminderDispatcher,
    sender: FakePushSender,
    clock: FakeClock,
) -> None:
    account = await _make_account(db_session)
    await make_push_device(db_session, await make_user_session(db_session, account.user))
    sender.add(PushResult(PushOutcome.ACCEPTED, 201), RETRY)

    await dispatcher.tick()
    clock.advance(timedelta(minutes=1))
    await dispatcher.tick()

    assert len(sender.sent) == 3
    assert sender.sent[2].target == sender.sent[1].target


async def test_one_failing_account_does_not_stop_the_others(
    db_session: AsyncSession, dispatcher: ReminderDispatcher, sender: FakePushSender
) -> None:
    broken = await _make_account(db_session, "broken@example.com")
    await db_session.execute(delete(UserLanguage).where(UserLanguage.user_id == broken.user.id))
    healthy = await _make_account(db_session)

    await dispatcher.tick()

    assert [p.target.endpoint for p in sender.sent] == [healthy.device.endpoint]


@pytest.mark.parametrize(
    "change",
    [{"enabled": False}, {"reminder_time": time(20), "schedule_updated_at": _at(19)}],
    ids=["disabled", "rescheduled"],
)
async def test_change_during_another_accounts_send_is_respected(
    db_session: AsyncSession,
    dispatcher: ReminderDispatcher,
    sender: FakePushSender,
    change: dict[str, Any],
) -> None:
    accounts = [
        await _make_account(db_session, "first@example.com"),
        await _make_account(db_session, "second@example.com"),
    ]
    first, second = sorted(accounts, key=lambda account: account.user.id)

    async def _change_second() -> None:
        await db_session.execute(
            update(ReminderPreferences)
            .where(ReminderPreferences.user_id == second.user.id)
            .values(**change)
        )

    sender._on_call = _change_second

    await dispatcher.tick()

    assert [p.target.endpoint for p in sender.sent] == [first.device.endpoint]
    assert await _slots(db_session, second.user) == []


async def test_send_failure_keeps_the_other_device_and_hides_the_endpoint(
    db_session: AsyncSession,
    dispatcher: ReminderDispatcher,
    sender: FakePushSender,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # O logger do módulo pode estar em cache do structlog, fora do alcance do `capture_logs`.
    monkeypatch.setattr(dispatch, "logger", structlog.get_logger(dispatch.__name__))
    account = await _make_account(db_session)
    await make_push_device(db_session, await make_user_session(db_session, account.user))

    async def _fail_first() -> None:
        if len(sender.sent) == 1:
            raise RuntimeError(sender.sent[0].target.endpoint)

    sender._on_call = _fail_first

    with capture_logs() as logs:
        await dispatcher.tick()

    assert len(sender.sent) == 2
    assert {log["event"] for log in logs} == {"reminder_send_failed", "reminder_sent"}
    assert all(sent.target.endpoint not in str(logs) for sent in sender.sent)


@pytest_asyncio.fixture
async def committed_user(engine: AsyncEngine) -> AsyncIterator[User]:
    sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
    async with sessionmaker() as db:
        user = User(email="reminder-concurrency@example.com", password_hash="x")
        db.add(user)
        await db.commit()
    try:
        yield user
    finally:
        async with sessionmaker() as db:
            await db.execute(delete(User).where(User.id == user.id))
            await db.commit()


async def test_only_one_of_two_concurrent_claims_wins(
    engine: AsyncEngine, committed_user: User
) -> None:
    sessionmaker = async_sessionmaker(engine, expire_on_commit=False)

    async def _claim(db: AsyncSession) -> bool:
        return await claim_slot(
            db, committed_user.id, TODAY, Slot.REMINDER, None, None, created_at=_at(19)
        )

    async with sessionmaker() as first, sessionmaker() as second:
        assert await _claim(first)
        blocked = asyncio.create_task(_claim(second))
        await asyncio.sleep(0.2)
        assert not blocked.done()  # espera a transação que reservou
        await first.commit()
        assert not await blocked


async def test_slot_is_committed_before_the_send(
    engine: AsyncEngine, committed_user: User, clock: FakeClock
) -> None:
    """RN-015: com sessões reais, outra conexão só enxerga a reserva se ela foi confirmada."""
    sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
    async with sessionmaker() as db:
        await make_user_language(db, committed_user)
        await make_push_device(db, await make_user_session(db, committed_user))
        await make_reminder_preferences(
            db, committed_user, activated_at=YESTERDAY, schedule_updated_at=YESTERDAY
        )
        await db.commit()
    seen: list[int] = []

    async def _count_from_another_connection() -> None:
        async with sessionmaker() as other:
            seen.append(len(await _slots(other, committed_user)))

    sender = FakePushSender(on_call=_count_from_another_connection)

    await ReminderDispatcher(sessionmaker, sender, clock).tick()
    await ReminderDispatcher(sessionmaker, sender, clock).tick()

    assert seen == [1]
    assert len(sender.sent) == 1


async def _move_to(
    db: AsyncSession, user: User, time_zone: str | None, changed_at: datetime | None = None
) -> None:
    user.time_zone = time_zone
    user.time_zone_changed_at = changed_at
    await db.flush()


async def test_each_account_is_notified_at_its_own_time(
    db_session: AsyncSession,
    dispatcher: ReminderDispatcher,
    sender: FakePushSender,
    clock: FakeClock,
) -> None:
    brasilia = await _make_account(db_session)
    manaus = await _make_account(db_session, "manaus@example.com")
    await _move_to(db_session, manaus.user, MANAUS)

    await dispatcher.tick()
    assert [push.target.endpoint for push in sender.sent] == [brasilia.device.endpoint]
    clock.advance(timedelta(hours=1))
    await dispatcher.tick()

    assert [push.target.endpoint for push in sender.sent] == [
        brasilia.device.endpoint,
        manaus.device.endpoint,
    ]
    assert sender.sent[1].ttl_seconds == 150 * 60  # até as 21h30 de Manaus
    (row,) = await _slots(db_session, manaus.user)
    assert (row.day, row.slot) == (TODAY, "reminder")


async def test_repeated_day_does_not_repeat_the_daily_reminder(
    db_session: AsyncSession,
    dispatcher: ReminderDispatcher,
    sender: FakePushSender,
    clock: FakeClock,
) -> None:
    account = await _make_account(db_session)
    await dispatcher.tick()

    clock.advance(timedelta(minutes=10))  # 18h10 em Manaus: as 19h de lá ainda vão chegar
    await _move_to(db_session, account.user, MANAUS, clock.now())
    clock.advance(timedelta(minutes=50))  # 19h em Manaus
    await dispatcher.tick()

    assert len(sender.sent) == 1
    assert [row.kind for row in await _slots(db_session, account.user)] == ["daily"]


async def test_repeated_day_does_not_repeat_the_streak_notice(
    db_session: AsyncSession,
    dispatcher: ReminderDispatcher,
    sender: FakePushSender,
    clock: FakeClock,
) -> None:
    account = await _make_account(db_session)
    for days_ago in (1, 2):
        await make_study_day(db_session, account.user, TODAY - timedelta(days=days_ago))
    clock.advance(timedelta(hours=2, minutes=30))  # 21h30 em Brasília
    await dispatcher.tick()

    clock.advance(timedelta(minutes=5))
    await _move_to(db_session, account.user, MANAUS, clock.now())
    clock.advance(timedelta(minutes=55))  # 21h30 em Manaus
    await dispatcher.tick()

    assert len(sender.sent) == 1
    assert [row.kind for row in await _slots(db_session, account.user)] == ["streak"]


@pytest.mark.parametrize(("reported", "sent"), [("America/Sao_Paulo", 1), ("America/Bahia", 0)])
async def test_first_report_of_brasilia_keeps_the_reminder_of_the_day(
    db_session: AsyncSession,
    dispatcher: ReminderDispatcher,
    sender: FakePushSender,
    clock: FakeClock,
    reported: str,
    sent: int,
) -> None:
    """Sair de nulo para Brasília não é troca; a Bahia tem a mesma hora, mas é outra região."""
    account = await _make_account(db_session)
    clock.advance(timedelta(minutes=5))

    await report_time_zone(
        db_session, account.user.id, clock.now(), reported=reported, device=DeviceKind.PHONE
    )
    await dispatcher.tick()

    assert len(sender.sent) == sent


async def test_first_term_and_activation_days_follow_the_account_zone(
    db_session: AsyncSession,
) -> None:
    account = await _make_account(db_session, with_term=False)
    # 0h30 em Brasília; em Manaus ainda é o dia anterior.
    await make_term(db_session, account.user, "give up", created_at=_at(0, 30))

    days = {}
    for zone in (BUSINESS_TZ, ZoneInfo(MANAUS)):
        prefs = ReminderSchedule(time(19), _at(0, 30), _at(0, 30), zone, None)
        state = await load_account_state(db_session, account.user.id, prefs, _at(12))
        days[zone.key] = (state.first_term_day, state.activated_day)

    yesterday = TODAY - timedelta(days=1)
    assert days == {BUSINESS_TZ.key: (TODAY, TODAY), MANAUS: (yesterday, yesterday)}


async def test_day_already_studied_ahead_is_not_notified(
    db_session: AsyncSession,
    dispatcher: ReminderDispatcher,
    sender: FakePushSender,
    clock: FakeClock,
) -> None:
    account = await _make_account(db_session)
    # Estudou à 0h30 de Brasília do dia seguinte e depois foi para Manaus.
    await make_study_day(db_session, account.user, TODAY + timedelta(days=1))
    await _move_to(db_session, account.user, MANAUS, YESTERDAY)

    clock.advance(timedelta(days=1, hours=1))
    await dispatcher.tick()

    assert sender.sent == []
    assert [row.kind for row in await _slots(db_session, account.user)] == [None]


async def test_zone_is_read_again_before_sending(
    db_session: AsyncSession, clock: FakeClock
) -> None:
    first = await _make_account(db_session)
    second = await _make_account(db_session, "second@example.com")
    later, earlier = sorted([first, second], key=lambda a: a.user.id, reverse=True)

    async def move_the_next_account() -> None:
        await _move_to(db_session, later.user, MANAUS, clock.now())

    sender = FakePushSender(on_call=move_the_next_account)
    await ReminderDispatcher(single_session_factory(db_session), sender, clock).tick()

    assert [push.target.endpoint for push in sender.sent] == [earlier.device.endpoint]
    assert await _slots(db_session, later.user) == []
