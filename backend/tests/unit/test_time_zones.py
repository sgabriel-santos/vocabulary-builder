from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import pytest

from app.domain.time_zones import (
    DEFAULT_TIME_ZONE,
    DeviceKind,
    accepts_report,
    is_known_time_zone,
    local_date,
    local_day_start,
    resolve_time_zone,
)

MANAUS = "America/Manaus"


@pytest.mark.parametrize(
    ("current", "reported", "device", "expected"),
    [
        (None, MANAUS, DeviceKind.PHONE, True),
        (None, MANAUS, DeviceKind.COMPUTER, True),
        ("America/Sao_Paulo", MANAUS, DeviceKind.PHONE, True),
        ("America/Sao_Paulo", MANAUS, DeviceKind.COMPUTER, False),
        (MANAUS, MANAUS, DeviceKind.PHONE, False),
        (None, "Mars/Olympus", DeviceKind.PHONE, False),
        (MANAUS, "", DeviceKind.PHONE, False),
    ],
)
def test_who_changes_the_time_zone(
    current: str | None, reported: str, device: DeviceKind, expected: bool
) -> None:
    assert accepts_report(current, reported, device) is expected


@pytest.mark.parametrize("name", [MANAUS, "Asia/Calcutta", "UTC"])
def test_known_regions(name: str) -> None:
    assert is_known_time_zone(name)


@pytest.mark.parametrize("name", ["localtime", "Factory", "../x", "America", ""])
def test_refused_regions(name: str) -> None:
    assert not is_known_time_zone(name)


@pytest.mark.parametrize("name", [None, "Mars/Olympus", "../x"])
def test_missing_or_unknown_zone_falls_back_to_brasilia(name: str | None) -> None:
    assert resolve_time_zone(name) == DEFAULT_TIME_ZONE


def test_local_date_depends_on_the_zone() -> None:
    # 23:30 em Manaus já é o dia seguinte em Brasília.
    moment = datetime(2026, 12, 11, 3, 30, tzinfo=UTC)

    assert local_date(moment, resolve_time_zone(MANAUS)) == date(2026, 12, 10)
    assert local_date(moment, resolve_time_zone(None)) == date(2026, 12, 11)


def test_day_turns_at_midnight_in_brasilia_without_a_zone() -> None:
    before = datetime(2026, 12, 7, 2, 59, tzinfo=UTC)
    after = datetime(2026, 12, 7, 3, 0, tzinfo=UTC)
    assert local_date(before, DEFAULT_TIME_ZONE) == date(2026, 12, 6)
    assert local_date(after, DEFAULT_TIME_ZONE) == date(2026, 12, 7)


def test_local_date_refuses_naive_datetime() -> None:
    with pytest.raises(ValueError):
        local_date(datetime(2026, 12, 11), DEFAULT_TIME_ZONE)


@pytest.mark.parametrize(
    ("zone", "day", "expected"),
    [
        # Meia-noite inexistente: o dia começa à 1h (UTC-3).
        ("America/Santiago", date(2026, 9, 6), datetime(2026, 9, 6, 4, tzinfo=UTC)),
        # Meia-noite repetida: vale a primeira (UTC-4).
        ("America/Havana", date(2026, 11, 1), datetime(2026, 11, 1, 4, tzinfo=UTC)),
    ],
)
def test_day_start_on_daylight_saving_change(zone: str, day: date, expected: datetime) -> None:
    assert local_day_start(day, ZoneInfo(zone)) == expected
