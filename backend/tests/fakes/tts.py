from collections.abc import Awaitable, Callable

from app.ports.tts import TTSError, TTSResult


def tts_result(text: str, *, latency_ms: int = 700) -> TTSResult:
    return TTSResult(
        audio=f"mp3:{text}".encode(),
        mime_type="audio/mpeg",
        characters=len(text),
        latency_ms=latency_ms,
    )


class FakeTTSProvider:
    """Devolve, em ordem, os resultados (ou levanta os erros) roteirizados pelo teste.

    Sem roteiro, sintetiza qualquer texto com sucesso.
    """

    def __init__(
        self,
        script: list[TTSResult | TTSError] | None = None,
        *,
        on_call: Callable[[str], Awaitable[None]] | None = None,
    ) -> None:
        self._script = list(script or [])
        self._on_call = on_call
        self.calls: list[str] = []
        self.voices: list[str] = []

    @property
    def provider(self) -> str:
        return "fake"

    def add(self, *steps: TTSResult | TTSError) -> None:
        self._script.extend(steps)

    async def synthesize(self, text: str, voice: str) -> TTSResult:
        self.calls.append(text)
        self.voices.append(voice)
        if self._on_call is not None:
            await self._on_call(text)
        if not self._script:
            return tts_result(text)
        step = self._script.pop(0)
        if isinstance(step, TTSError):
            raise step
        return step
