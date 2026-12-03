from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from app.ports.llm import LLMError, LLMResult, RepairTurn


@dataclass(frozen=True)
class FakeCall:
    system: str
    user: str
    json_schema: dict[str, Any]
    history: list[RepairTurn]


def fake_result(text: str, tokens_in: int = 1000, tokens_out: int = 1000) -> LLMResult:
    return LLMResult(text, tokens_in, tokens_out, 800)


class FakeLLMProvider:
    """Devolve, em ordem, as respostas (ou levanta as exceções) roteirizadas pelo teste."""

    def __init__(
        self,
        script: list[LLMResult | LLMError] | None = None,
        *,
        on_call: Callable[[FakeCall], Awaitable[None]] | None = None,
        model: str = "fake-model",
    ) -> None:
        self._script = list(script or [])
        self._on_call = on_call
        self._model = model
        self.calls: list[FakeCall] = []

    @property
    def provider(self) -> str:
        return "fake"

    @property
    def model(self) -> str:
        return self._model

    def add(self, *steps: LLMResult | LLMError) -> None:
        self._script.extend(steps)

    async def generate_json(
        self,
        *,
        system: str,
        user: str,
        json_schema: dict[str, Any],
        history: list[RepairTurn],
    ) -> LLMResult:
        call = FakeCall(system=system, user=user, json_schema=json_schema, history=list(history))
        self.calls.append(call)
        if self._on_call is not None:
            await self._on_call(call)
        if not self._script:
            raise AssertionError("FakeLLMProvider: nenhuma resposta roteirizada para esta chamada")
        step = self._script.pop(0)
        if isinstance(step, LLMError):
            raise step
        return step
