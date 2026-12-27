from typing import Protocol

from app.domain.push import PushResult, PushTarget
from app.domain.reminder_texts import PushMessage


class PushSender(Protocol):
    async def send(self, target: PushTarget, message: PushMessage, ttl_seconds: int) -> PushResult:
        """Nunca levanta: o erro traria o endereço do aparelho para o log."""
        ...
