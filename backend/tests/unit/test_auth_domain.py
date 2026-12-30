from datetime import UTC, datetime, timedelta

import pytest

from app.domain.auth import (
    EMAIL_MAX,
    SESSION_RENEW_INTERVAL,
    InvalidEmail,
    InvalidPassword,
    check_password,
    hash_token,
    is_session_expired,
    normalize_email,
    parse_email,
    session_expires_at,
    should_renew_session,
)
from tests.fakes.clock import FakeClock

NOW = datetime(2026, 1, 1, 12, tzinfo=UTC)


def test_normalize_email_lowercases_and_strips() -> None:
    assert normalize_email("  User@Example.COM \n") == "user@example.com"


def test_session_expires_at_adds_ttl() -> None:
    assert session_expires_at(NOW, timedelta(days=60)) == NOW + timedelta(days=60)


def test_session_is_expired_at_exact_expiry() -> None:
    assert is_session_expired(expires_at=NOW, now=NOW)


def test_session_not_expired_before_expiry() -> None:
    assert not is_session_expired(expires_at=NOW + timedelta(seconds=1), now=NOW)


def test_session_renewed_only_after_one_hour() -> None:
    clock = FakeClock(NOW)
    last_seen_at = clock.now()

    clock.advance(SESSION_RENEW_INTERVAL)
    assert not should_renew_session(last_seen_at, clock.now())

    clock.advance(timedelta(seconds=1))
    assert should_renew_session(last_seen_at, clock.now())


def test_hash_token_is_deterministic_and_not_plaintext() -> None:
    token = "some-random-token"
    digest = hash_token(token)

    assert digest == hash_token(token)
    assert digest != token
    assert len(digest) == 64
    assert digest != hash_token("another-token")


def test_parse_email_normalizes_and_accepts_up_to_the_column_size() -> None:
    longest = "a" * (EMAIL_MAX - len("@example.com")) + "@example.com"

    assert parse_email(" Ana@Example.com ") == "ana@example.com"
    assert parse_email(longest) == longest
    with pytest.raises(InvalidEmail):
        parse_email("a" + longest)


@pytest.mark.parametrize(
    "email", ["", "ana", "@example.com", "ana@", "a@b@c", "ana @example.com", "ana\0@example.com"]
)
def test_parse_email_rejects_bad_format(email: str) -> None:
    with pytest.raises(InvalidEmail):
        parse_email(email)


def test_password_goes_from_8_to_1024_characters() -> None:
    check_password("a" * 8)
    check_password("a" * 1024)
    for password in ("a" * 7, "a" * 1025):
        with pytest.raises(InvalidPassword):
            check_password(password)
