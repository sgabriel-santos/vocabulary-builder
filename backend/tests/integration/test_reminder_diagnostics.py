"""Situação dos lembretes e aviso de teste (CLI `send-test-push`)."""

from datetime import date, datetime, time

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import User
from app.application.reminders.diagnostics import (
    TEST_MESSAGE,
    diagnose_reminders,
    send_test_push,
)
from app.cli import __main__ as cli
from app.core.config import Settings
from app.domain.enrichment import BUSINESS_TZ
from app.domain.push import PushOutcome, PushResult, PushTarget
from app.domain.reminders import Slot
from tests.factories import (
    make_push_device,
    make_reminder_preferences,
    make_reminder_slot,
    make_study_day,
    make_user_session,
)
from tests.fakes.push import FakePushSender

TODAY = date(2026, 1, 15)
NOW = datetime(2026, 1, 15, 22, 30, tzinfo=BUSINESS_TZ)  # já é dia 16 em UTC


async def _user(db: AsyncSession, email: str = "push@example.com") -> User:
    user = User(email=email, password_hash="x")
    db.add(user)
    await db.flush()
    return user


async def test_unknown_account(db_session: AsyncSession) -> None:
    assert await diagnose_reminders(db_session, "nobody@example.com", NOW) is None


async def test_account_that_never_touched_reminders(db_session: AsyncSession) -> None:
    user = await _user(db_session)

    diagnosis = await diagnose_reminders(db_session, user.email, NOW)

    assert diagnosis is not None
    assert (diagnosis.enabled, diagnosis.reminder_time) == (False, None)
    assert (diagnosis.studied_today, diagnosis.slots_today, diagnosis.targets) == (False, [], [])


async def test_reports_today_and_only_the_account_devices(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    other = await _user(db_session, "other@example.com")
    await make_reminder_preferences(db_session, user, reminder_time=time(19, 30))
    await make_study_day(db_session, user, TODAY)
    await make_reminder_slot(db_session, user, date(2026, 1, 14))
    await make_reminder_slot(db_session, user, TODAY, slot=Slot.STREAK, kind=None)
    for owner, endpoint in ((user, "https://push.example.com/a"), (other, "https://b.example/")):
        session = await make_user_session(db_session, owner)
        await make_push_device(db_session, session, endpoint=endpoint)

    diagnosis = await diagnose_reminders(db_session, " Push@Example.com ", NOW)

    assert diagnosis is not None
    assert (diagnosis.enabled, diagnosis.reminder_time) == (True, time(19, 30))
    assert diagnosis.studied_today
    assert diagnosis.slots_today == [("streak", None)]
    assert [target.endpoint for target in diagnosis.targets] == ["https://push.example.com/a"]
    assert "push.example.com" not in repr(diagnosis)


async def test_today_is_the_one_of_the_account_zone(
    db_session: AsyncSession, capsys: pytest.CaptureFixture[str]
) -> None:
    user = await _user(db_session)
    user.time_zone = "Asia/Seoul"  # já é dia 16 lá
    await make_reminder_preferences(db_session, user)
    await make_study_day(db_session, user, TODAY)

    diagnosis = await diagnose_reminders(db_session, user.email, NOW)

    assert diagnosis is not None
    assert not diagnosis.studied_today
    assert diagnosis.time_zone.key == "Asia/Seoul"
    cli._print_diagnosis(diagnosis)
    assert "Agora no fuso da conta (Asia/Seoul): " in capsys.readouterr().out


async def test_sends_the_test_message_once_per_device() -> None:
    targets = [PushTarget(f"https://push.example.com/{n}", "key", "auth") for n in range(2)]
    sender = FakePushSender([PushResult(PushOutcome.RETRY, status_code=429)])

    results = await send_test_push(sender, targets)

    assert [result.outcome for result in results] == [PushOutcome.RETRY, PushOutcome.ACCEPTED]
    assert [sent.target for sent in sender.sent] == targets
    assert {sent.message for sent in sender.sent} == {TEST_MESSAGE}


@pytest.mark.parametrize(
    ("outcome", "status", "code"),
    [(PushOutcome.ACCEPTED, 201, 0), (PushOutcome.REJECTED, 403, 1)],
)
async def test_command_prints_the_outcome_without_the_endpoint(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    outcome: PushOutcome,
    status: int,
    code: int,
) -> None:
    user = await _user(db_session)
    session = await make_user_session(db_session, user)
    await make_push_device(db_session, session, endpoint="https://push.example.com/secret-path")
    diagnosis = await diagnose_reminders(db_session, user.email, NOW)

    async def fake_diagnose(settings: Settings, email: str) -> object:
        return diagnosis

    sender = FakePushSender([PushResult(outcome, status_code=status)])
    monkeypatch.setattr(cli, "_diagnose", fake_diagnose)
    monkeypatch.setattr(cli, "get_push_sender", lambda settings: sender)
    private_key, public_key = cli.generate_vapid_keys()
    settings = Settings(vapid_private_key=private_key, vapid_public_key=public_key)

    assert await cli._send_test_push(settings, user.email, 0) == code

    out = capsys.readouterr().out
    assert f"push.example.com: {outcome.value} ({status})" in out
    assert "secret-path" not in out
