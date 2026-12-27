import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.adapters.db.models import User
from app.application.time_zone import TimeZoneReport, report_time_zone
from app.domain.time_zones import DeviceKind

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
EARLIER = NOW - timedelta(days=3)
SAO_PAULO, MANAUS, TOKYO = "America/Sao_Paulo", "America/Manaus", "Asia/Tokyo"


async def _user(db: AsyncSession, time_zone: str | None, email: str = "tz@example.com") -> User:
    changed_at = None if time_zone is None else EARLIER
    user = User(
        email=email, password_hash="x", time_zone=time_zone, time_zone_changed_at=changed_at
    )
    db.add(user)
    await db.flush()
    return user


@pytest.mark.parametrize(
    ("current", "reported", "device", "stored", "changed"),
    [
        (None, MANAUS, DeviceKind.PHONE, MANAUS, True),
        (None, MANAUS, DeviceKind.COMPUTER, MANAUS, True),
        (None, SAO_PAULO, DeviceKind.PHONE, SAO_PAULO, False),
        (SAO_PAULO, MANAUS, DeviceKind.PHONE, MANAUS, True),
        (SAO_PAULO, MANAUS, DeviceKind.COMPUTER, SAO_PAULO, False),
        (MANAUS, MANAUS, DeviceKind.PHONE, MANAUS, False),
        (MANAUS, "Mars/Olympus", DeviceKind.PHONE, MANAUS, False),
        (None, "Mars/Olympus", DeviceKind.PHONE, None, False),
    ],
)
async def test_report_time_zone(
    db_session: AsyncSession,
    current: str | None,
    reported: str,
    device: DeviceKind,
    stored: str | None,
    changed: bool,
) -> None:
    user = await _user(db_session, current)
    other = await _user(db_session, TOKYO, "other-tz@example.com")

    report = await report_time_zone(db_session, user.id, NOW, reported=reported, device=device)

    await db_session.refresh(user)
    await db_session.refresh(other)
    assert report == TimeZoneReport(time_zone=stored or SAO_PAULO, changed=changed)
    assert user.time_zone == stored
    assert user.time_zone_changed_at == (NOW if changed else (None if current is None else EARLIER))
    assert (other.time_zone, other.time_zone_changed_at) == (TOKYO, EARLIER)


async def test_two_phones_at_once_do_not_fail(engine: AsyncEngine) -> None:
    sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
    async with sessionmaker() as db:
        user = await _user(db, None, "tz-concurrency@example.com")
        await db.commit()

    async def _report(zone: str) -> TimeZoneReport:
        async with sessionmaker() as db:
            return await report_time_zone(db, user.id, NOW, reported=zone, device=DeviceKind.PHONE)

    try:
        reports = await asyncio.gather(_report(MANAUS), _report(TOKYO))
        assert [(r.time_zone, r.changed) for r in reports] == [(MANAUS, True), (TOKYO, True)]
        async with sessionmaker() as db:
            stored = await db.get_one(User, user.id)
        assert stored.time_zone in {MANAUS, TOKYO}
    finally:
        async with sessionmaker() as db:
            await db.execute(delete(User).where(User.id == user.id))
            await db.commit()
