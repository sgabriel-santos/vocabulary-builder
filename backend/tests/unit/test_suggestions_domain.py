"""Texto de entrada e resposta da IA da captura em português (RN-001 a RN-003, §5 do FRD)."""

import json
from typing import Any

import pytest

from app.domain.languages import Language
from app.domain.suggestions import (
    SourceTextInvalid,
    SuggestionOutcome,
    SuggestionValidationError,
    suggestion_json_schema,
    validate_distinction,
    validate_source_text,
    validate_suggestions,
)
from app.domain.terms import TermValidationError

TYPED = "texto digitado secreto"


def item(expression: str = "sleeve", **fields: Any) -> dict[str, Any]:
    return {"expression": expression, "explanation_pt": "Parte da roupa."} | fields


def raw(*suggestions: dict[str, Any], outcome: str = "suggestions") -> str:
    return json.dumps({"outcome": outcome, "suggestions": list(suggestions)})


@pytest.mark.parametrize("text", ["a", "7", "a" * 100])
def test_source_text_within_limits(text: str) -> None:
    assert validate_source_text(text) == text


@pytest.mark.parametrize("text", ["", "   ", "?!...", "a" * 101])
def test_source_text_invalid(text: str) -> None:
    with pytest.raises(SourceTextInvalid):
        validate_source_text(text)


def test_source_text_collapses_spaces_and_composes_accents() -> None:
    assert validate_source_text("  bom \t\n  dia ") == "bom dia"
    assert validate_source_text("avo\u0301") == "av\u00f3"
    assert validate_source_text(f"  {'a' * 100}  ") == "a" * 100


@pytest.mark.parametrize("outcome", ["unrecognized", "full_sentence"])
def test_outcome_without_suggestions(outcome: str) -> None:
    result = validate_suggestions(raw(outcome=outcome), Language.EN)

    assert result.outcome == SuggestionOutcome(outcome)
    assert result.suggestions == []
    with pytest.raises(SuggestionValidationError, match="must be empty"):
        validate_suggestions(raw(item(), outcome=outcome), Language.EN)


def test_single_suggestion_drops_distinction() -> None:
    result = validate_suggestions(raw(item("  give   up ", distinction_pt="Desistir")), Language.EN)

    (suggestion,) = result.suggestions
    assert suggestion.expression == "give up"
    assert suggestion.distinction_pt is None


@pytest.mark.parametrize("explanation", [None, "", "   "])
def test_single_suggestion_requires_explanation(explanation: str | None) -> None:
    with pytest.raises(SuggestionValidationError, match="explanation_pt is required"):
        validate_suggestions(raw(item(explanation_pt=explanation)), Language.EN)


def test_options_keep_order_and_explanation_is_optional() -> None:
    result = validate_suggestions(
        raw(
            item("mango", distinction_pt="A fruta", explanation_pt=None),
            item("sleeve", distinction_pt="A parte da roupa"),
        ),
        Language.EN,
    )

    assert [s.expression for s in result.suggestions] == ["mango", "sleeve"]


@pytest.mark.parametrize("second", [None, "", "a fruta"])
def test_options_require_different_distinctions(second: str | None) -> None:
    body = raw(item("mango", distinction_pt="A fruta"), item("sleeve", distinction_pt=second))
    with pytest.raises(SuggestionValidationError, match="distinction_pt"):
        validate_suggestions(body, Language.EN)


@pytest.mark.parametrize("explanation", [None, "Parte da roupa."])
def test_same_normalized_text_counts_once(explanation: str | None) -> None:
    body = raw(item("Sleeve", distinction_pt="A"), item("sleeve.", distinction_pt="B"))
    if explanation is None:
        body = raw(item("Sleeve", explanation_pt=None), item("sleeve.", explanation_pt=None))
        with pytest.raises(SuggestionValidationError, match="explanation_pt"):
            validate_suggestions(body, Language.EN)
        return

    (suggestion,) = validate_suggestions(body, Language.EN).suggestions
    assert (suggestion.expression, suggestion.distinction_pt) == ("Sleeve", None)


@pytest.mark.parametrize(
    "body",
    [
        raw(),
        raw(*(item(f"w{i}", distinction_pt=str(i)) for i in range(4))),
        raw(item("?!")),
        raw(item("a" * 201)),
        raw(item(explanation_pt="a" * 201)),
        raw(item(distinction_pt="a" * 61)),
        raw(item(romanization="x")),
        "not json",
    ],
)
def test_invalid_responses(body: str) -> None:
    with pytest.raises(SuggestionValidationError):
        validate_suggestions(body, Language.EN)


def test_korean_suggestion() -> None:
    body = raw(item("안녕하세요", romanization="annyeonghaseyo", speech_level="polite"))

    (suggestion,) = validate_suggestions(body, Language.KO).suggestions

    assert suggestion.model_dump()["romanization"] == "annyeonghaseyo"


@pytest.mark.parametrize(
    "suggestion",
    [item("hello", romanization="hello"), item("안녕"), item("안녕", romanization=" ")],
)
def test_korean_requires_hangul_and_romanization(suggestion: dict[str, Any]) -> None:
    with pytest.raises(SuggestionValidationError):
        validate_suggestions(raw(suggestion), Language.KO)


@pytest.mark.parametrize(
    "body",
    [
        raw(item(TYPED, explanation_pt=None)),
        raw(item(f"{TYPED} {'a' * 201}")),
        raw(item(TYPED), outcome="unrecognized"),
        raw(item(TYPED, distinction_pt="x"), item("other", distinction_pt="x")),
    ],
)
def test_error_messages_do_not_repeat_the_text(body: str) -> None:
    with pytest.raises(SuggestionValidationError) as error:
        validate_suggestions(body, Language.EN)

    assert TYPED not in str(error.value)


def test_english_schema_has_no_korean_fields() -> None:
    def fields(language: Language) -> set[str]:
        schema = suggestion_json_schema(language)
        return set(schema["properties"]["suggestions"]["items"]["properties"])

    assert fields(Language.EN) == {"expression", "explanation_pt", "distinction_pt"}
    assert fields(Language.KO) == fields(Language.EN) | {"romanization", "speech_level"}


def test_distinction_is_trimmed_and_limited() -> None:
    assert validate_distinction(None) is None
    assert validate_distinction("  ") is None
    assert validate_distinction(f"  {'a' * 60} ") == "a" * 60
    with pytest.raises(TermValidationError) as e:
        validate_distinction("a" * 61)
    assert (e.value.field, e.value.max) == ("distinction", 60)
