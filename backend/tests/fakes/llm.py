import json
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


def enrichment_response(canonical: str = "give up", **overrides: Any) -> dict[str, Any]:
    """Resposta válida da IA para `canonical`, sem ocorrências."""
    response: dict[str, Any] = {
        "recognized": True,
        "canonical_form": canonical,
        "is_spelling_correction": False,
        "term_type": "phrasal_verb",
        "ipa_us": "/test/",
        "senses": [
            {
                "part_of_speech": "verb",
                "definition": "to stop trying",
                "definition_pt": "parar de tentar",
                "translation_pt": "desistir",
                "is_common": True,
            },
            {
                "part_of_speech": "verb",
                "definition": "to stop a habit",
                "definition_pt": "deixar um hábito",
                "translation_pt": "largar",
                "is_common": True,
            },
        ],
        "occurrence_senses": [],
        "inflections": [],
        "register": "neutral",
        "cefr_level": "B1",
        "frequency": "common",
        "collocations": [],
        "synonyms": [],
        "antonyms": [],
        "common_confusions": [],
        "example_sentences": [
            {
                "text": f"Sentence {i} with {canonical}.",
                "translation_pt": f"Frase {i}.",
                "sense": sense,
                "used_form": canonical,
            }
            for i, sense in enumerate((1, 2, 1), start=1)
        ],
    }
    return response | overrides


def korean_enrichment_response(canonical: str = "먹다", **overrides: Any) -> dict[str, Any]:
    """Resposta válida da IA para um verbo coreano, sem ocorrências."""
    response = enrichment_response(canonical)
    for key in ("ipa_us", "inflections"):
        del response[key]
    response["term_type"] = "word"
    response["senses"] = [
        {
            "part_of_speech": "verb",
            "definition": "음식을 입에 넣어 삼키다",
            "definition_pt": "pôr comida na boca e engolir",
            "translation_pt": "comer",
            "is_common": True,
        }
    ]
    response["example_sentences"] = [
        {
            "text": f"저는 매일 {canonical[:-1]}어요 {i}.",
            "translation_pt": f"Frase {i}.",
            "sense": 1,
            "used_form": f"{canonical[:-1]}어요",
        }
        for i in range(1, 4)
    ]
    response["romanization"] = "meokda"
    stem = canonical[:-1]
    response["speech_forms"] = {
        "informal": f"{stem}어",
        "polite": f"{stem}어요",
        "formal": f"{stem}습니다",
        "informal_past": f"{stem}었어",
        "polite_past": f"{stem}었어요",
        "formal_past": f"{stem}었습니다",
    }
    return response | overrides


def enrichment_result(canonical: str = "give up", **overrides: Any) -> LLMResult:
    return fake_result(json.dumps(enrichment_response(canonical, **overrides)))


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
