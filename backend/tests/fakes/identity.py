from dataclasses import dataclass
from urllib.parse import urlencode

from app.ports.identity import GoogleIdentity, IdentityError

FAKE_AUTHORIZATION_URL = "https://google.test/auth"


@dataclass(frozen=True)
class Exchange:
    code: str
    code_verifier: str
    nonce: str


class FakeGoogleIdentity:
    """Devolve sempre `result`, ou o levanta se for erro; o teste o troca entre as idas."""

    def __init__(self, result: GoogleIdentity | IdentityError | None = None) -> None:
        self.result = result or GoogleIdentity(sub="google-sub", email="ana@example.com")
        self.exchanges: list[Exchange] = []

    def authorization_url(self, state: str, nonce: str, code_challenge: str) -> str:
        params = {"state": state, "nonce": nonce, "code_challenge": code_challenge}
        return f"{FAKE_AUTHORIZATION_URL}?{urlencode(params)}"

    async def exchange(self, code: str, code_verifier: str, nonce: str) -> GoogleIdentity:
        self.exchanges.append(Exchange(code, code_verifier, nonce))
        if isinstance(self.result, IdentityError):
            raise self.result
        return self.result
