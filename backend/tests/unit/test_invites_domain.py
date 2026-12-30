from datetime import UTC, datetime, timedelta

import pytest

from app.domain.invites import (
    ACCOUNTS_MAX,
    DAYS_MAX,
    NOTE_MAX,
    InvalidInviteInput,
    InviteStatus,
    check_max_accounts,
    invite_expires_at,
    invite_status,
    normalize_note,
)

NOW = datetime(2026, 12, 29, 12, tzinfo=UTC)
TICK = timedelta(microseconds=1)


@pytest.mark.parametrize(
    ("cancelled", "used", "expires_at", "expected"),
    [
        (False, 1, NOW + TICK, InviteStatus.VALID),
        (False, 1, NOW, InviteStatus.EXPIRED),
        (False, 1, NOW - TICK, InviteStatus.EXPIRED),
        (False, 2, NOW + TICK, InviteStatus.EXHAUSTED),
        (False, 2, NOW, InviteStatus.EXHAUSTED),
        (True, 0, NOW + TICK, InviteStatus.CANCELLED),
        (True, 2, NOW, InviteStatus.CANCELLED),
    ],
)
def test_status(cancelled: bool, used: int, expires_at: datetime, expected: InviteStatus) -> None:
    status = invite_status(
        cancelled_at=NOW if cancelled else None,
        used_accounts=used,
        max_accounts=2,
        expires_at=expires_at,
        now=NOW,
    )

    assert status is expected


def test_expiration_counts_periods_of_24_hours() -> None:
    assert invite_expires_at(NOW, 7) == NOW + timedelta(hours=7 * 24)


@pytest.mark.parametrize("value", [0, -1, DAYS_MAX + 1])
def test_days_out_of_range(value: int) -> None:
    with pytest.raises(InvalidInviteInput):
        invite_expires_at(NOW, value)


@pytest.mark.parametrize("value", [0, -1, ACCOUNTS_MAX + 1])
def test_accounts_out_of_range(value: int) -> None:
    with pytest.raises(InvalidInviteInput):
        check_max_accounts(value)


def test_note() -> None:
    assert normalize_note("  Ana, inglês ") == "Ana, inglês"
    assert normalize_note("   ") is None
    assert normalize_note(None) is None
    assert normalize_note("a" * NOTE_MAX) == "a" * NOTE_MAX
    with pytest.raises(InvalidInviteInput):
        normalize_note("a" * (NOTE_MAX + 1))
