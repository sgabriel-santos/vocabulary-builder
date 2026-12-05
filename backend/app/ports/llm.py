from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class LLMResult:
    text: str
    input_tokens: int | None
    output_tokens: int | None
    latency_ms: int


@dataclass(frozen=True)
class RepairTurn:
    """Resposta inválida anterior e a instrução de correção enviada em seguida (RN-008)."""

    previous_response: str
    repair_instruction: str


class LLMError(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        *,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
        latency_ms: int = 0,
    ) -> None:
        super().__init__(code, message)
        self.code = code
        self.message = message
        # Uma falha depois da resposta (ex.: bloqueio) ainda consome tokens (RN-016).
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens
        self.latency_ms = latency_ms


class LLMTransientError(LLMError):
    """Indisponibilidade, tempo esgotado, limite de requisições: vale retentar (RN-009)."""


class LLMConfigError(LLMError):
    """Credencial inválida, modelo inexistente, pedido recusado: retentar não adianta (RN-009)."""


class LLMProvider(Protocol):
    @property
    def provider(self) -> str: ...

    @property
    def model(self) -> str: ...

    async def generate_json(
        self,
        *,
        system: str,
        user: str,
        json_schema: dict[str, Any],
        history: list[RepairTurn],
    ) -> LLMResult:
        """Gera uma resposta JSON conforme o schema; levanta `LLMError` em falha."""
        ...
