"""Adapter do Gemini (SDK `google-genai`) para o port `LLMProvider`."""

import time
from typing import Any

import httpx
from google import genai
from google.genai import errors, types

from app.ports.llm import LLMConfigError, LLMResult, LLMTransientError, RepairTurn

PROVIDER_NAME = "gemini"
_TRANSIENT_STATUS = {408, 429}


class GeminiProvider:
    def __init__(
        self,
        *,
        api_key: str | None,
        model: str,
        timeout_seconds: float,
        temperature: float,
        thinking_level: str | None = None,
        client: genai.Client | None = None,
    ) -> None:
        self._model = model
        self._temperature = temperature
        self._thinking_level = thinking_level
        if client is None and api_key:
            client = genai.Client(
                api_key=api_key,
                http_options=types.HttpOptions(
                    timeout=int(timeout_seconds * 1000),  # o SDK usa milissegundos
                    # As retentativas são do processamento (RN-009), uma camada só.
                    retry_options=types.HttpRetryOptions(attempts=1),
                ),
            )
        self._client = client

    @property
    def provider(self) -> str:
        return PROVIDER_NAME

    @property
    def model(self) -> str:
        return self._model

    async def generate_json(
        self,
        *,
        system: str,
        user: str,
        json_schema: dict[str, Any],
        history: list[RepairTurn],
    ) -> LLMResult:
        if self._client is None:
            raise LLMConfigError("missing_api_key", "GEMINI_API_KEY is not configured")

        start = time.perf_counter()
        try:
            response = await self._client.aio.models.generate_content(
                model=self._model,
                contents=_contents(user, history),
                config=self._config(system, json_schema),
            )
        except errors.APIError as e:
            raise _from_api_error(e, _elapsed_ms(start)) from e
        except httpx.TimeoutException as e:
            raise LLMTransientError("timeout", str(e), latency_ms=_elapsed_ms(start)) from e
        except TimeoutError as e:
            raise LLMTransientError("timeout", str(e), latency_ms=_elapsed_ms(start)) from e
        except httpx.TransportError as e:
            raise LLMTransientError(
                "connection_error", str(e), latency_ms=_elapsed_ms(start)
            ) from e
        latency_ms = _elapsed_ms(start)

        input_tokens, output_tokens = _tokens(response.usage_metadata)
        text = response.text
        if not text:
            raise LLMTransientError(
                "empty_response",
                f"response has no text (finish_reason={_finish_reason(response)})",
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                latency_ms=latency_ms,
            )
        return LLMResult(
            text=text,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            latency_ms=latency_ms,
        )

    def _config(self, system: str, json_schema: dict[str, Any]) -> types.GenerateContentConfig:
        thinking = (
            types.ThinkingConfig(thinking_level=types.ThinkingLevel[self._thinking_level.upper()])
            if self._thinking_level
            else None
        )
        return types.GenerateContentConfig(
            system_instruction=system,
            response_mime_type="application/json",
            response_json_schema=json_schema,
            temperature=self._temperature,
            thinking_config=thinking,
        )


def _contents(user: str, history: list[RepairTurn]) -> list[types.Content]:
    contents = [types.Content(role="user", parts=[types.Part(text=user)])]
    for turn in history:
        contents.append(
            types.Content(role="model", parts=[types.Part(text=turn.previous_response)])
        )
        contents.append(
            types.Content(role="user", parts=[types.Part(text=turn.repair_instruction)])
        )
    return contents


def _tokens(
    usage: types.GenerateContentResponseUsageMetadata | None,
) -> tuple[int | None, int | None]:
    if usage is None:
        return None, None
    candidates, thoughts = usage.candidates_token_count, usage.thoughts_token_count
    # Tokens de raciocínio são cobrados como saída.
    output = (
        None if candidates is None and thoughts is None else (candidates or 0) + (thoughts or 0)
    )
    return usage.prompt_token_count, output


def _finish_reason(response: types.GenerateContentResponse) -> str | None:
    if not response.candidates or response.candidates[0].finish_reason is None:
        return None
    return str(response.candidates[0].finish_reason.value)


def _from_api_error(error: errors.APIError, latency_ms: int) -> LLMTransientError | LLMConfigError:
    code = f"http_{error.code}"
    message = f"{error.status or ''} {error.message or ''}".strip()
    if error.code in _TRANSIENT_STATUS or error.code >= 500:
        return LLMTransientError(code, message, latency_ms=latency_ms)
    return LLMConfigError(code, message, latency_ms=latency_ms)


def _elapsed_ms(start: float) -> int:
    return round((time.perf_counter() - start) * 1000)
