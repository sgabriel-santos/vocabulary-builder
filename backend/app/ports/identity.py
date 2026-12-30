from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class GoogleIdentity:
    """Quem se identificou no Google, com o e-mail já verificado por ele (RN-022)."""

    sub: str = field(repr=False)
    email: str = field(repr=False)


class IdentityError(Exception):
    """Só o código do erro: o que o Google devolve não pode chegar ao log."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class GoogleIdentityProvider(Protocol):
    def authorization_url(self, state: str, nonce: str, code_challenge: str) -> str:
        """Endereço do Google para onde o navegador vai; `code_challenge` é o S256 do PKCE."""
        ...

    async def exchange(self, code: str, code_verifier: str, nonce: str) -> GoogleIdentity:
        """Troca o código do retorno pela identidade; levanta `IdentityError` em falha."""
        ...
