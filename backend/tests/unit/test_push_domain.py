"""Validação do registro do aparelho (blueprint §6.6)."""

import base64
from datetime import timedelta

import pytest

from app.domain.push import InvalidPushTarget, retry_delay, validate_push_target


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


P256DH = _b64(b"\x04" + b"k" * 64)
AUTH = _b64(b"a" * 16)


@pytest.mark.parametrize(
    "endpoint",
    [
        "https://fcm.googleapis.com/fcm/send/abc",
        "https://fcm.googleapis.com:443/wp/abc",
        "https://updates.push.services.mozilla.com/wpush/v2/abc",
        "https://web.push.apple.com/abc",
        "https://db5p.notify.windows.com/w/?token=abc",
    ],
)
def test_accepts_known_push_services(endpoint: str) -> None:
    assert validate_push_target(endpoint, P256DH + "=", AUTH + "==").p256dh == P256DH


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://fcm.googleapis.com/fcm/send/abc",
        "https://127.0.0.1/fcm",
        "https://[::1]/fcm",
        "https://fcm.googleapis.com:8443/fcm",
        "https://fcm.googleapis.com:abc/fcm",
        "https://fcm.googleapis.com.evil.com/fcm",
        "https://evil-fcm.googleapis.com/fcm",
        "https://push.apple.com.evil.com/fcm",
        "https://user@fcm.googleapis.com/fcm",
        "https://evil.com\\@fcm.googleapis.com/fcm",
        "https://fcm.googleapis.com/ fcm",
        "https://fcm.googleapis.com/" + "a" * 2048,
        "",
    ],
)
def test_rejects_other_addresses(endpoint: str) -> None:
    with pytest.raises(InvalidPushTarget) as error:
        validate_push_target(endpoint, P256DH, AUTH)
    assert str(error.value) == "endpoint"


@pytest.mark.parametrize(
    ("p256dh", "auth", "field"),
    [
        (_b64(b"\x04" + b"k" * 63), AUTH, "p256dh"),
        (_b64(b"\x03" + b"k" * 64), AUTH, "p256dh"),
        ("não é base64", AUTH, "p256dh"),
        (P256DH, _b64(b"a" * 15), "auth"),
        (P256DH, "", "auth"),
        (P256DH, "a", "auth"),
    ],
)
def test_rejects_bad_keys(p256dh: str, auth: str, field: str) -> None:
    with pytest.raises(InvalidPushTarget) as error:
        validate_push_target("https://fcm.googleapis.com/x", p256dh, auth)
    assert str(error.value) == field


def test_target_repr_hides_the_device() -> None:
    target = validate_push_target("https://fcm.googleapis.com/secret", P256DH, AUTH)
    assert repr(target) == "PushTarget()"


@pytest.mark.parametrize(("retry_after", "expected"), [(None, 60), (5, 30), (-10, 30), (120, 120)])
def test_retry_delay_has_default_and_minimum(retry_after: int | None, expected: int) -> None:
    value = None if retry_after is None else timedelta(seconds=retry_after)
    assert retry_delay(value) == timedelta(seconds=expected)
