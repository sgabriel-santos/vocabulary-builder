from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from app.domain.push import PushOutcome, PushResult, PushTarget
from app.domain.reminder_texts import PushMessage


@dataclass(frozen=True)
class SentPush:
    target: PushTarget
    message: PushMessage
    ttl_seconds: int


class FakePushSender:
    """Devolve, em ordem, os resultados roteirizados; sem roteiro, tudo é aceito."""

    def __init__(
        self,
        script: list[PushResult] | None = None,
        *,
        on_call: Callable[[], Awaitable[None]] | None = None,
    ) -> None:
        self._script = list(script or [])
        self._on_call = on_call
        self.sent: list[SentPush] = []

    def add(self, *results: PushResult) -> None:
        self._script.extend(results)

    async def send(self, target: PushTarget, message: PushMessage, ttl_seconds: int) -> PushResult:
        self.sent.append(SentPush(target, message, ttl_seconds))
        if self._on_call is not None:
            await self._on_call()
        if not self._script:
            return PushResult(PushOutcome.ACCEPTED, status_code=201)
        return self._script.pop(0)
