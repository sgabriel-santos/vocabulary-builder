from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class TTSResult:
    audio: bytes
    mime_type: str
    characters: int
    latency_ms: int


class TTSError(Exception):
    def __init__(self, code: str, message: str, *, latency_ms: int = 0) -> None:
        super().__init__(code, message)
        self.code = code
        self.message = message
        self.latency_ms = latency_ms


class TTSTransientError(TTSError):
    """Indisponibilidade, tempo esgotado, limite de requisições: vale retentar (RN-006)."""


class TTSConfigError(TTSError):
    """Credencial ausente ou inválida, voz inexistente: retentar não adianta (RN-006)."""


class TTSProvider(Protocol):
    @property
    def provider(self) -> str: ...

    @property
    def voice(self) -> str: ...

    async def synthesize(self, text: str) -> TTSResult:
        """Gera a fala de `text`; levanta `TTSError` em falha."""
        ...
