import base64
import json
import logging
import traceback
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any
from urllib.parse import parse_qs, parse_qsl, urlsplit

import httpx
import pytest
from structlog.testing import capture_logs

from app.adapters.identity.google import AUTHORIZATION_URL, TOKEN_URL, GoogleOpenIdProvider
from app.core.config import Settings
from app.core.container import get_google_identity
from app.ports.identity import GoogleIdentity, IdentityError
from tests.fakes.clock import FakeClock

NOW = datetime(2026, 12, 29, 12, tzinfo=UTC)
NOW_TS = int(NOW.timestamp())
CLIENT_ID = "client-id.apps.googleusercontent.com"
SECRET = "client-secret-value"
REDIRECT_URI = "https://app.example.com/api/v1/auth/google/callback"
CODE = "auth-code-value"
VERIFIER = "code-verifier-value"
NONCE = "nonce-value"
EMAIL = "ana@example.com"
SUB = "10769150350006150715113082367"
CLAIMS: dict[str, Any] = {
    "iss": "https://accounts.google.com",
    "aud": CLIENT_ID,
    "exp": NOW_TS + 3600,
    "nonce": NONCE,
    "email": EMAIL,
    "email_verified": True,
    "sub": SUB,
}

Handler = Callable[[httpx.Request], httpx.Response]


def _segment(value: object) -> str:
    return base64.urlsafe_b64encode(json.dumps(value).encode()).rstrip(b"=").decode()


def _id_token(claims: object) -> str:
    return f"{_segment({'alg': 'RS256'})}.{_segment(claims)}.c2lnbmF0dXJl"


def _answers(claims: object) -> Handler:
    body = {"access_token": "access-token-value", "id_token": _id_token(claims)}
    return lambda _: httpx.Response(200, json=body)


def _provider(handler: Handler) -> GoogleOpenIdProvider:
    return GoogleOpenIdProvider(
        client_id=CLIENT_ID,
        client_secret=SECRET,
        redirect_uri=REDIRECT_URI,
        clock=FakeClock(NOW),
        timeout_seconds=10,
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )


async def _exchange(handler: Handler) -> GoogleIdentity:
    return await _provider(handler).exchange(CODE, VERIFIER, NONCE)


def test_authorization_url_carries_openid_and_pkce_parameters() -> None:
    url = _provider(_answers(CLAIMS)).authorization_url("the-state", NONCE, "the-challenge")

    assert url.split("?")[0] == AUTHORIZATION_URL
    assert dict(parse_qsl(urlsplit(url).query)) == {
        "client_id": CLIENT_ID,
        "redirect_uri": REDIRECT_URI,
        "response_type": "code",
        "scope": "openid email",
        "prompt": "select_account",
        "state": "the-state",
        "nonce": NONCE,
        "code_challenge": "the-challenge",
        "code_challenge_method": "S256",
    }


async def test_exchange_sends_secret_and_verifier_in_the_body() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return _answers(CLAIMS)(request)

    identity = await _exchange(handler)

    assert identity == GoogleIdentity(sub=SUB, email=EMAIL)
    (request,) = seen
    assert (request.method, str(request.url)) == ("POST", TOKEN_URL)
    assert parse_qs(request.content.decode()) == {
        "grant_type": ["authorization_code"],
        "code": [CODE],
        "code_verifier": [VERIFIER],
        "client_id": [CLIENT_ID],
        "client_secret": [SECRET],
        "redirect_uri": [REDIRECT_URI],
    }


@pytest.mark.parametrize(
    "change",
    [
        {"iss": "accounts.google.com"},
        {"exp": NOW_TS - 59},
        {"sub": "9" * 255},
        {"email": "Ana@Example.com"},
    ],
    ids=["short-issuer", "within-tolerance", "longest-sub", "email-case"],
)
async def test_accepted_variations(change: dict[str, Any]) -> None:
    claims = CLAIMS | change

    assert await _exchange(_answers(claims)) == GoogleIdentity(sub=claims["sub"], email=EMAIL)


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"iss": "https://evil.example.com"}, "wrong_issuer"),
        ({"aud": "another-client"}, "wrong_audience"),
        ({"aud": [CLIENT_ID]}, "wrong_audience"),
        ({"exp": NOW_TS - 60}, "expired_id_token"),
        ({"exp": None}, "expired_id_token"),
        ({"nonce": "another-nonce"}, "wrong_nonce"),
        ({"nonce": None}, "wrong_nonce"),
        ({"email_verified": False}, "email_not_verified"),
        ({"email_verified": "true"}, "email_not_verified"),
        ({"email_verified": None}, "email_not_verified"),
        ({"sub": "9" * 256}, "invalid_sub"),
        ({"sub": ""}, "invalid_sub"),
        ({"sub": None}, "invalid_sub"),
        ({"email": None}, "invalid_email"),
        ({"email": "ana"}, "invalid_email"),
    ],
)
async def test_each_id_token_check_fails_on_its_own(change: dict[str, Any], code: str) -> None:
    with pytest.raises(IdentityError) as exc_info:
        await _exchange(_answers(CLAIMS | change))

    assert exc_info.value.code == code


def _raises(error: Exception) -> Handler:
    def handler(request: httpx.Request) -> httpx.Response:
        raise error

    return handler


# Cada resposta ecoa os segredos, para provar que nenhum deles escapa pelo erro.
_ECHO = f"{CODE} {SECRET} {EMAIL}"
FAILURES: list[tuple[Handler, str]] = [
    (lambda _: httpx.Response(400, json={"error": "invalid_grant", "x": _ECHO}), "http_400"),
    (lambda _: httpx.Response(500, text=_ECHO), "http_500"),
    (_raises(httpx.ReadTimeout(_ECHO)), "timeout"),
    (_raises(httpx.ConnectError(_ECHO)), "connection_error"),
    (lambda _: httpx.Response(200, text=_ECHO), "invalid_response"),
    (lambda _: httpx.Response(200, json=[_ECHO]), "missing_id_token"),
    (lambda _: httpx.Response(200, json={"access_token": _ECHO}), "missing_id_token"),
    (lambda _: httpx.Response(200, json={"id_token": _ECHO}), "invalid_id_token"),
    (_answers([_ECHO]), "invalid_id_token"),
    (_answers(CLAIMS | {"nonce": "x"}), "wrong_nonce"),
]


@pytest.mark.parametrize(("handler", "code"), FAILURES)
async def test_failure_carries_only_the_code(
    handler: Handler, code: str, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)

    with capture_logs() as logs, pytest.raises(IdentityError) as exc_info:
        await _exchange(handler)

    assert exc_info.value.code == code
    # O mesmo texto que iria para o log com `logger.exception`.
    exposed = "".join(traceback.format_exception(exc_info.value)) + caplog.text + str(logs)
    for secret in (CODE, SECRET, EMAIL, VERIFIER, _id_token(CLAIMS)):
        assert secret not in exposed


async def test_success_logs_nothing_sensitive(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)

    with capture_logs() as logs:
        identity = await _exchange(_answers(CLAIMS))

    exposed = caplog.text + str(logs) + repr(identity)
    for secret in (CODE, SECRET, EMAIL, SUB, VERIFIER, _id_token(CLAIMS)):
        assert secret not in exposed


def test_container_needs_both_credentials(test_settings: Settings) -> None:
    only_id = test_settings.model_copy(update={"google_client_id": CLIENT_ID})
    both = Settings.model_validate(
        test_settings.model_dump() | {"google_client_id": CLIENT_ID, "google_client_secret": SECRET}
    )

    assert get_google_identity(test_settings) is None
    assert get_google_identity(only_id) is None
    provider = get_google_identity(both)
    assert provider is not None
    assert get_google_identity(both) is provider
    query = dict(parse_qsl(urlsplit(provider.authorization_url("s", "n", "c")).query))
    assert query["redirect_uri"] == "http://localhost:5173/api/v1/auth/google/callback"
