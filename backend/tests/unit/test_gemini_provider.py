from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock

import httpx
import pytest
from google import genai
from google.genai import errors, types

from app.adapters.llm.gemini import GeminiProvider
from app.ports.llm import LLMConfigError, LLMError, LLMTransientError, RepairTurn

SCHEMA = {"type": "object", "properties": {"recognized": {"type": "boolean"}}}


def _response(
    text: str | None = '{"recognized": true}',
    *,
    usage: types.GenerateContentResponseUsageMetadata | None = None,
    finish_reason: types.FinishReason = types.FinishReason.STOP,
) -> types.GenerateContentResponse:
    parts = [types.Part(text=text)] if text is not None else []
    return types.GenerateContentResponse(
        candidates=[
            types.Candidate(
                content=types.Content(role="model", parts=parts), finish_reason=finish_reason
            )
        ],
        usage_metadata=usage,
    )


def _provider(
    outcome: types.GenerateContentResponse | Exception, **overrides: Any
) -> tuple[GeminiProvider, AsyncMock]:
    generate = AsyncMock()
    if isinstance(outcome, Exception):
        generate.side_effect = outcome
    else:
        generate.return_value = outcome
    client = SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(generate_content=generate)))
    fields: dict[str, Any] = {
        "api_key": None,
        "model": "gemini-2.5-flash-lite",
        "timeout_seconds": 60,
        "temperature": 0.4,
        "client": cast(genai.Client, client),
    }
    return GeminiProvider(**(fields | overrides)), generate


async def _call(provider: GeminiProvider, history: list[RepairTurn] | None = None) -> Any:
    return await provider.generate_json(
        system="system prompt", user="user prompt", json_schema=SCHEMA, history=history or []
    )


async def test_sends_prompt_schema_and_settings() -> None:
    provider, generate = _provider(_response())

    await _call(provider)

    kwargs = generate.await_args.kwargs
    assert kwargs["model"] == "gemini-2.5-flash-lite"
    assert [(c.role, c.parts[0].text) for c in kwargs["contents"]] == [("user", "user prompt")]
    config: types.GenerateContentConfig = kwargs["config"]
    assert config.system_instruction == "system prompt"
    assert config.response_mime_type == "application/json"
    assert config.response_json_schema == SCHEMA
    assert config.temperature == 0.4
    assert config.thinking_config is None


async def test_repair_history_becomes_alternating_turns() -> None:
    provider, generate = _provider(_response())

    await _call(provider, [RepairTurn(previous_response="{bad}", repair_instruction="fix it")])

    contents = generate.await_args.kwargs["contents"]
    assert [(c.role, c.parts[0].text) for c in contents] == [
        ("user", "user prompt"),
        ("model", "{bad}"),
        ("user", "fix it"),
    ]


async def test_thinking_level_is_sent_when_configured() -> None:
    provider, generate = _provider(_response(), thinking_level="minimal")

    await _call(provider)

    config = generate.await_args.kwargs["config"]
    assert config.thinking_config.thinking_level == types.ThinkingLevel.MINIMAL


async def test_returns_text_tokens_and_latency() -> None:
    usage = types.GenerateContentResponseUsageMetadata(
        prompt_token_count=1500, candidates_token_count=1200, thoughts_token_count=300
    )
    provider, _ = _provider(_response(usage=usage))

    result = await _call(provider)

    assert result.text == '{"recognized": true}'
    assert result.input_tokens == 1500
    # Tokens de raciocínio são cobrados como saída.
    assert result.output_tokens == 1500
    assert result.latency_ms >= 0


async def test_missing_usage_metadata_gives_no_tokens() -> None:
    provider, _ = _provider(_response(usage=None))

    result = await _call(provider)

    assert (result.input_tokens, result.output_tokens) == (None, None)


async def test_empty_response_is_transient_and_keeps_tokens() -> None:
    usage = types.GenerateContentResponseUsageMetadata(prompt_token_count=1500)
    provider, _ = _provider(_response(None, usage=usage, finish_reason=types.FinishReason.SAFETY))

    with pytest.raises(LLMTransientError) as exc:
        await _call(provider)

    assert exc.value.code == "empty_response"
    assert "SAFETY" in exc.value.message
    assert exc.value.input_tokens == 1500


def _api_error(code: int, status: str) -> errors.APIError:
    return errors.APIError(code, {"error": {"code": code, "message": "boom", "status": status}})


@pytest.mark.parametrize(
    ("code", "status", "expected"),
    [
        (429, "RESOURCE_EXHAUSTED", LLMTransientError),
        (408, "DEADLINE_EXCEEDED", LLMTransientError),
        (500, "INTERNAL", LLMTransientError),
        (503, "UNAVAILABLE", LLMTransientError),
        (400, "INVALID_ARGUMENT", LLMConfigError),
        (401, "UNAUTHENTICATED", LLMConfigError),
        (403, "PERMISSION_DENIED", LLMConfigError),
        (404, "NOT_FOUND", LLMConfigError),
    ],
)
async def test_api_errors_are_classified(code: int, status: str, expected: type[LLMError]) -> None:
    provider, _ = _provider(_api_error(code, status))

    with pytest.raises(expected) as exc:
        await _call(provider)

    assert exc.value.code == f"http_{code}"
    assert status in exc.value.message


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (httpx.ReadTimeout("slow"), "timeout"),
        (TimeoutError("slow"), "timeout"),
        (httpx.ConnectError("refused"), "connection_error"),
    ],
)
async def test_transport_errors_are_transient(error: Exception, code: str) -> None:
    provider, _ = _provider(error)

    with pytest.raises(LLMTransientError) as exc:
        await _call(provider)

    assert exc.value.code == code


async def test_missing_api_key_is_a_config_error() -> None:
    provider = GeminiProvider(
        api_key=None, model="gemini-2.5-flash-lite", timeout_seconds=60, temperature=0.4
    )

    with pytest.raises(LLMConfigError) as exc:
        await _call(provider)

    assert exc.value.code == "missing_api_key"


def test_identifies_provider_and_model() -> None:
    provider, _ = _provider(_response())

    assert (provider.provider, provider.model) == ("gemini", "gemini-2.5-flash-lite")
