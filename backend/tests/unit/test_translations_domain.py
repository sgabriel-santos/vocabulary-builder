import json
import unicodedata

import pytest

from app.domain.translations import (
    CONTEXT_TRANSLATION_MAX,
    TranslationValidationError,
    context_translation_json_schema,
    validate_context_translation,
    visible_translation,
)


def _raw(**data: object) -> str:
    return json.dumps(data)


def test_valid_translation_is_stripped_and_keeps_line_breaks() -> None:
    raw = _raw(translation_pt="  Ele desistiu.\nDe novo.  ")
    assert validate_context_translation(raw) == "Ele desistiu.\nDe novo."


def test_translation_is_normalized_to_nfc() -> None:
    raw = _raw(translation_pt=unicodedata.normalize("NFD", "Não"))
    assert validate_context_translation(raw) == "Não"


def test_translation_with_maximum_length_is_accepted() -> None:
    text = "a" * CONTEXT_TRANSLATION_MAX
    assert validate_context_translation(_raw(translation_pt=text)) == text


@pytest.mark.parametrize(
    "raw",
    [
        _raw(translation_pt=""),
        _raw(translation_pt="   \n "),
        _raw(translation_pt="a" * (CONTEXT_TRANSLATION_MAX + 1)),
        _raw(translation_pt="Oi.", note="extra"),
        _raw(),
        "not json",
    ],
    ids=["empty", "blank", "too_long", "extra_field", "missing_field", "invalid_json"],
)
def test_invalid_translation_is_rejected(raw: str) -> None:
    with pytest.raises(TranslationValidationError) as error:
        validate_context_translation(raw)
    assert error.value.message


def test_json_schema_asks_for_the_translation() -> None:
    schema = context_translation_json_schema()
    assert schema["required"] == ["translation_pt"]
    assert schema["additionalProperties"] is False


@pytest.mark.parametrize(
    ("sentence", "translation"),
    [
        ("Eu desisto.", "Eu desisto."),
        ("Eu  desisto.\n", "eu desisto."),
        ("Não vou.", unicodedata.normalize("NFD", "NÃO VOU.")),
        (None, "Eu desisto."),
        ("I give up.", None),
        ("I give up.", ""),
    ],
)
def test_translation_is_hidden(sentence: str | None, translation: str | None) -> None:
    assert visible_translation(sentence, translation) is None


def test_different_translation_is_visible() -> None:
    assert visible_translation("I give up.", "Eu desisto.") == "Eu desisto."
