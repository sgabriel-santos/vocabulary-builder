import json
from typing import Any

import pytest

from app.domain.enrichment import (
    EnrichmentErrorCode,
    EnrichmentInputError,
    EnrichmentRequest,
    EnrichmentValidationError,
)
from app.domain.enrichment_schema import (
    EnglishEnrichment,
    EnrichmentPatch,
    KoreanEnrichment,
    SensePatch,
    apply_enrichment_patch,
    enrichment_json_schema,
    pronunciation,
    to_payload,
    validate_result,
)
from app.domain.languages import Language
from app.domain.terms import TermType

EN_REQ = EnrichmentRequest(term_text="run", occurrence_numbers=())
KO_REQ = EnrichmentRequest(term_text="먹다", occurrence_numbers=())


def _common(canonical: str, pos: str, sentence: str, used_form: str) -> dict[str, Any]:
    return {
        "recognized": True,
        "canonical_form": canonical,
        "is_spelling_correction": False,
        "term_type": "word",
        "senses": [
            {
                "part_of_speech": pos,
                "definition": "def",
                "definition_pt": "def pt",
                "translation_pt": "trad",
                "is_common": True,
            }
        ],
        "register": "neutral",
        "cefr_level": "A1",
        "frequency": "common",
        "collocations": [],
        "synonyms": [],
        "antonyms": [],
        "common_confusions": [],
        "example_sentences": [
            {"text": sentence, "translation_pt": "t", "sense": 1, "used_form": used_form}
            for _ in range(3)
        ],
    }


def en(**over: Any) -> str:
    data = _common("run", "verb", "She Runs fast.", "runs")
    data |= {"ipa_us": "/rʌn/", "inflections": ["runs", "ran"]}
    return json.dumps(data | over)


def ko(**over: Any) -> str:
    data = _common("먹다", "verb", "저는 밥을 먹어요.", "먹어요")
    data |= {
        "romanization": "meokda",
        "conjugations": {
            "dictionary": "먹다",
            "present_polite": "먹어요",
            "past_polite": "먹었어요",
            "formal": "먹습니다",
        },
        "speech_level": "polite",
    }
    return json.dumps(data | over)


def invalid(raw: str, req: EnrichmentRequest, lang: Language, fragment: str) -> None:
    with pytest.raises(EnrichmentValidationError) as e:
        validate_result(raw, req, lang)
    assert fragment in e.value.message


def test_english_valid() -> None:
    result = validate_result(en(), EN_REQ, Language.EN)
    assert isinstance(result, EnglishEnrichment)


def test_used_form_not_in_text() -> None:
    data = json.loads(en())
    data["example_sentences"][0]["used_form"] = "jumps"
    invalid(json.dumps(data), EN_REQ, Language.EN, "used_form must appear exactly")


def test_used_form_typographic_quotes_and_case() -> None:
    data = json.loads(en())
    data["example_sentences"] = [
        {
            "text": "It\u2019s Running.",
            "translation_pt": "t",
            "sense": 1,
            "used_form": "it's running",
        }
    ] * 3
    validate_result(json.dumps(data), EN_REQ, Language.EN)


def test_english_requires_ipa() -> None:
    data = json.loads(en())
    del data["ipa_us"]
    invalid(json.dumps(data), EN_REQ, Language.EN, "ipa_us is required")


def test_korean_valid_verb_and_noun() -> None:
    assert isinstance(validate_result(ko(), KO_REQ, Language.KO), KoreanEnrichment)
    noun = json.loads(ko())
    noun["senses"][0]["part_of_speech"] = "noun"
    del noun["conjugations"]
    noun_req = EnrichmentRequest(term_text="먹다", occurrence_numbers=())
    validate_result(json.dumps(noun), noun_req, Language.KO)


def test_korean_verb_without_conjugations() -> None:
    data = json.loads(ko())
    del data["conjugations"]
    invalid(json.dumps(data), KO_REQ, Language.KO, "conjugations is required")


def test_korean_noun_with_conjugations() -> None:
    data = json.loads(ko())
    data["senses"][0]["part_of_speech"] = "noun"
    invalid(json.dumps(data), KO_REQ, Language.KO, "conjugations must be absent")


def test_korean_dictionary_differs() -> None:
    data = json.loads(ko())
    data["conjugations"]["dictionary"] = "마시다"
    invalid(json.dumps(data), KO_REQ, Language.KO, "dictionary must equal canonical_form")


def test_korean_phrasal_verb() -> None:
    invalid(ko(term_type="phrasal_verb"), KO_REQ, Language.KO, "phrasal_verb does not apply")


def test_korean_term_without_hangul() -> None:
    req = EnrichmentRequest(term_text="apple", occurrence_numbers=())
    invalid(ko(), req, Language.KO, "not Korean text")
    assert not validate_result('{"recognized": false}', req, Language.KO).recognized


def test_korean_translation_offered_as_correction_asks_for_no_canonical_form() -> None:
    req = EnrichmentRequest(term_text="apple", occurrence_numbers=())
    invalid(
        '{"recognized": false, "canonical_form": "사과"}',
        req,
        Language.KO,
        "without canonical_form",
    )


def test_korean_invalid_speech_level() -> None:
    invalid(ko(speech_level="rude"), KO_REQ, Language.KO, "speech_level")


def test_korean_rejects_english_field() -> None:
    invalid(ko(ipa_us="/x/"), KO_REQ, Language.KO, "ipa_us")


@pytest.mark.parametrize("language", list(Language))
def test_json_schema_without_refs(language: Language) -> None:
    assert "$ref" not in json.dumps(enrichment_json_schema(language))


def test_korean_payload() -> None:
    payload = to_payload(validate_result(ko(), KO_REQ, Language.KO))
    assert payload["romanization"] == "meokda"
    assert payload["conjugations"]["formal"] == "먹습니다"
    assert payload["speech_level"] == "polite"
    assert payload["register"] == "neutral"
    assert not {"recognized", "example_sentences"} & payload.keys()
    assert pronunciation(payload, Language.KO) == "meokda"
    assert pronunciation(payload, Language.EN) is None


def _payload() -> dict[str, Any]:
    return {"senses": [{"definition": "a", "translation_pt": "b"}], "term_type": "word"}


def test_patch_definition_pt_creates_key() -> None:
    patch = EnrichmentPatch(senses=(SensePatch(0, definition_pt=" nova "),))
    out = apply_enrichment_patch(_payload(), patch, Language.EN)
    assert out["senses"][0]["definition_pt"] == "nova"
    assert "definition_pt" not in _payload()["senses"][0]


def test_patch_pronunciation_per_language() -> None:
    en_out = apply_enrichment_patch(_payload(), EnrichmentPatch(pronunciation="/x/"), Language.EN)
    ko_out = apply_enrichment_patch(_payload(), EnrichmentPatch(pronunciation="x"), Language.KO)
    assert en_out["ipa_us"] == "/x/"
    assert ko_out["romanization"] == "x"


def _error(patch: EnrichmentPatch, language: Language = Language.EN) -> EnrichmentInputError:
    with pytest.raises(EnrichmentInputError) as e:
        apply_enrichment_patch(_payload(), patch, language)
    return e.value


def test_patch_errors() -> None:
    assert _error(EnrichmentPatch(pronunciation="x" * 201)).code == EnrichmentErrorCode.TOO_LONG
    empty = EnrichmentPatch(senses=(SensePatch(0, definition=" "),))
    assert _error(empty).code == EnrichmentErrorCode.FIELD_REQUIRED
    long_pt = EnrichmentPatch(senses=(SensePatch(0, definition_pt="x" * 301),))
    assert _error(long_pt).code == EnrichmentErrorCode.TOO_LONG
    phrasal = EnrichmentPatch(term_type=TermType.PHRASAL_VERB)
    assert _error(phrasal, Language.KO).code == EnrichmentErrorCode.INVALID_TERM_TYPE
    bad = EnrichmentPatch(senses=(SensePatch(5, definition="x"),))
    assert _error(bad).code == EnrichmentErrorCode.INVALID_SENSE
