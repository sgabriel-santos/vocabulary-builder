"""Adapter do OpenID Connect do Google para o port `GoogleIdentityProvider`.

Os erros usam `from None`: a exceção original traria o código, os tokens ou o e-mail.
"""

from collections.abc import Mapping
from typing import Any
from urllib.parse import urlencode

import httpx
from google.auth import jwt

from app.domain.auth import is_valid_email, normalize_email
from app.ports.clock import Clock
from app.ports.identity import GoogleIdentity, IdentityError

AUTHORIZATION_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"  # noqa: S105
_ISSUERS = ("https://accounts.google.com", "accounts.google.com")
_EXPIRY_TOLERANCE_SECONDS = 60
_SUB_MAX = 255


class GoogleOpenIdProvider:
    def __init__(
        self,
        *,
        client_id: str,
        client_secret: str,
        redirect_uri: str,
        clock: Clock,
        timeout_seconds: float,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._client_id = client_id
        self._client_secret = client_secret
        self._redirect_uri = redirect_uri
        self._clock = clock
        self._http = http_client or httpx.AsyncClient(timeout=timeout_seconds)

    def authorization_url(self, state: str, nonce: str, code_challenge: str) -> str:
        params = {
            "client_id": self._client_id,
            "redirect_uri": self._redirect_uri,
            "response_type": "code",
            "scope": "openid email",
            "prompt": "select_account",
            "state": state,
            "nonce": nonce,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        }
        return f"{AUTHORIZATION_URL}?{urlencode(params)}"

    async def exchange(self, code: str, code_verifier: str, nonce: str) -> GoogleIdentity:
        id_token = await self._fetch_id_token(code, code_verifier)
        # Sem conferir a assinatura: o token veio direto do Google, por HTTPS e com o segredo.
        try:
            claims: Mapping[str, Any] = jwt.decode(id_token, verify=False)  # type: ignore[no-untyped-call]
        except ValueError:
            raise IdentityError("invalid_id_token") from None
        return self._identity(claims, nonce)

    async def _fetch_id_token(self, code: str, code_verifier: str) -> str:
        form = {
            "grant_type": "authorization_code",
            "code": code,
            "code_verifier": code_verifier,
            "client_id": self._client_id,
            "client_secret": self._client_secret,
            "redirect_uri": self._redirect_uri,
        }
        try:
            response = await self._http.post(TOKEN_URL, data=form)
        except httpx.TimeoutException:
            raise IdentityError("timeout") from None
        except httpx.RequestError:
            raise IdentityError("connection_error") from None
        if response.status_code != httpx.codes.OK:
            raise IdentityError(f"http_{response.status_code}")
        try:
            body = response.json()
        except ValueError:
            raise IdentityError("invalid_response") from None
        id_token = body.get("id_token") if isinstance(body, dict) else None
        if not isinstance(id_token, str) or not id_token:
            raise IdentityError("missing_id_token")
        return id_token

    def _identity(self, claims: Mapping[str, Any], nonce: str) -> GoogleIdentity:
        if claims.get("iss") not in _ISSUERS:
            raise IdentityError("wrong_issuer")
        if claims.get("aud") != self._client_id:
            raise IdentityError("wrong_audience")
        exp = claims.get("exp")
        now = self._clock.now().timestamp()
        if not isinstance(exp, int | float) or now >= exp + _EXPIRY_TOLERANCE_SECONDS:
            raise IdentityError("expired_id_token")
        if claims.get("nonce") != nonce:
            raise IdentityError("wrong_nonce")
        if claims.get("email_verified") is not True:
            raise IdentityError("email_not_verified")
        sub = claims.get("sub")
        if not isinstance(sub, str) or not 1 <= len(sub) <= _SUB_MAX:
            raise IdentityError("invalid_sub")
        email = claims.get("email")
        if not isinstance(email, str) or not is_valid_email(normalize_email(email)):
            raise IdentityError("invalid_email")
        return GoogleIdentity(sub=sub, email=normalize_email(email))
