import pytest

from app.domain.google_login import (
    ExistingAccount,
    GoogleOutcome,
    code_challenge,
    decide,
    is_invite_token,
    redirect_path,
    safe_return_to,
)

INVITE = "a" * 43
ACTIVE = ExistingAccount(suspended=False, has_google=True)
SUSPENDED = ExistingAccount(suspended=True, has_google=True)
PASSWORD_ONLY = ExistingAccount(suspended=False, has_google=False)


@pytest.mark.parametrize(
    ("linked", "same_email", "invite_valid", "expected"),
    [
        (ACTIVE, ACTIVE, None, GoogleOutcome.LOGGED_IN),
        # O e-mail do Google passou a ser o de outra conta: vale o identificador.
        (ACTIVE, PASSWORD_ONLY, None, GoogleOutcome.LOGGED_IN),
        (SUSPENDED, None, True, GoogleOutcome.SUSPENDED),
        (None, PASSWORD_ONLY, None, GoogleOutcome.LINK),
        (None, PASSWORD_ONLY, False, GoogleOutcome.LINK),
        (None, ACTIVE, True, GoogleOutcome.FAILED),
        (None, None, True, GoogleOutcome.SIGNUP),
        (None, None, False, GoogleOutcome.INVITE_INVALID),
        (None, None, None, GoogleOutcome.NO_INVITE),
    ],
)
def test_decide(
    linked: ExistingAccount | None,
    same_email: ExistingAccount | None,
    invite_valid: bool | None,
    expected: GoogleOutcome,
) -> None:
    assert decide(linked=linked, same_email=same_email, invite_valid=invite_valid) is expected


@pytest.mark.parametrize(
    ("outcome", "with_invite", "without_invite"),
    [
        (GoogleOutcome.LOGGED_IN, "/words?page=2", "/words?page=2"),
        (GoogleOutcome.SUSPENDED, "/login?google=suspended", "/login?google=suspended"),
        (GoogleOutcome.LINK, "/link-google", "/link-google"),
        (
            GoogleOutcome.SIGNUP,
            f"/invite/{INVITE}?google=ok&step=2",
            "/login?google=failed",
        ),
        (GoogleOutcome.INVITE_INVALID, f"/invite/{INVITE}", "/login?google=failed"),
        (GoogleOutcome.NO_INVITE, "/login?google=no_invite", "/login?google=no_invite"),
        (GoogleOutcome.FAILED, f"/invite/{INVITE}?google=failed", "/login?google=failed"),
    ],
)
def test_redirect_path(outcome: GoogleOutcome, with_invite: str, without_invite: str) -> None:
    target = "/words?page=2"
    assert redirect_path(outcome, invite_token=INVITE, return_to=target) == with_invite
    assert redirect_path(outcome, invite_token=None, return_to=target) == without_invite


def test_logged_in_without_return_to_goes_home() -> None:
    assert redirect_path(GoogleOutcome.LOGGED_IN, invite_token=None, return_to=None) == "/"


@pytest.mark.parametrize("path", ["/", "/words?page=2", "/a/b#c", "/login-help"])
def test_safe_return_to_accepts_internal_paths(path: str) -> None:
    assert safe_return_to(path) == path


@pytest.mark.parametrize(
    "path",
    [
        None,
        "",
        "words",
        "https://evil.example",
        "//evil.example",
        "/\\evil.example",
        "/\t/evil.example",
        "/a\r\nSet-Cookie: x=1",
        "/a\0",
        "/login",
        "/login/",
        "/login?redirect=%2F",
        "/login#x",
        "/" + "a" * 512,
    ],
)
def test_safe_return_to_ignores_the_rest(path: str | None) -> None:
    assert safe_return_to(path) is None


@pytest.mark.parametrize("value", ["", "a" * 42, "a" * 44, "a" * 42 + "/", "a" * 43 + "\n"])
def test_malformed_invite_token(value: str) -> None:
    assert not is_invite_token(value)


def test_code_challenge_matches_rfc_7636_example() -> None:
    verifier = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
    assert code_challenge(verifier) == "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"
