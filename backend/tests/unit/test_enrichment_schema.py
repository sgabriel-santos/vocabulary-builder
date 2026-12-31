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
        "speech_forms": {
            "informal": "먹어",
            "polite": "먹어요",
            "formal": "먹습니다",
            "informal_past": "먹었어",
            "polite_past": "먹었어요",
            "formal_past": "먹었습니다",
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
    del noun["speech_forms"]
    noun_req = EnrichmentRequest(term_text="먹다", occurrence_numbers=())
    validate_result(json.dumps(noun), noun_req, Language.KO)


def test_korean_verb_without_speech_forms() -> None:
    data = json.loads(ko())
    del data["speech_forms"]
    invalid(json.dumps(data), KO_REQ, Language.KO, "speech_forms is required")


def test_korean_verb_without_past_forms() -> None:
    data = json.loads(ko())
    del data["speech_forms"]["formal_past"]
    invalid(json.dumps(data), KO_REQ, Language.KO, "needs the past forms")


def test_korean_verb_canonical_form_not_in_dictionary_form() -> None:
    invalid(ko(canonical_form="먹어요"), KO_REQ, Language.KO, "ending in 다")


def _expression(**forms: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(ko(canonical_form="감사합니다"))
    data["senses"][0]["part_of_speech"] = "expression"
    data["speech_forms"] = {"informal": "고마워", "polite": "고마워요", "formal": "감사합니다"}
    data["speech_forms"] |= forms
    return data


def test_korean_expression_with_level_equivalents() -> None:
    result = validate_result(json.dumps(_expression()), KO_REQ, Language.KO)
    assert isinstance(result, KoreanEnrichment) and result.speech_forms is not None
    assert result.speech_forms.past() == (None, None, None)


def test_korean_expression_with_past_forms() -> None:
    data = _expression(polite_past="고마웠어요")
    invalid(json.dumps(data), KO_REQ, Language.KO, "past forms are only for verbs")


def test_korean_expression_must_include_the_term() -> None:
    data = _expression(formal="고맙습니다")
    invalid(json.dumps(data), KO_REQ, Language.KO, "must include canonical_form")


def test_korean_noun_with_speech_forms() -> None:
    data = json.loads(ko(canonical_form="질투"))
    data["senses"][0]["part_of_speech"] = "noun"
    data["speech_forms"] = {"informal": "질투", "polite": "질투예요", "formal": "질투입니다"}
    invalid(json.dumps(data), KO_REQ, Language.KO, "must be absent for nouns")


def test_korean_expression_without_the_term_among_its_forms() -> None:
    data = json.loads(ko(canonical_form="질투"))
    data["senses"][0]["part_of_speech"] = "expression"
    data["speech_forms"] = {"informal": "질투해", "polite": "질투해요", "formal": "질투합니다"}
    invalid(json.dumps(data), KO_REQ, Language.KO, "must include canonical_form")


def test_korean_rejects_old_conjugations_field() -> None:
    invalid(ko(conjugations={"dictionary": "먹다"}), KO_REQ, Language.KO, "conjugations")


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
    assert payload["speech_forms"]["formal_past"] == "먹었습니다"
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


INTENT_REQ = EnrichmentRequest(term_text="run", occurrence_numbers=(), intent_numbers=(1,))
_EXTRA_SENSE = {
    "part_of_speech": "noun",
    "definition": "other",
    "definition_pt": "outra",
    "translation_pt": "outra",
    "is_common": False,
}


def _with_extra_sense(*sentence_senses: int) -> dict[str, Any]:
    data = json.loads(en())
    return {
        "senses": [*data["senses"], _EXTRA_SENSE],
        "example_sentences": [
            data["example_sentences"][0] | {"sense": sense} for sense in sentence_senses
        ],
    }


def test_intended_meaning_may_stay_unassociated() -> None:
    validate_result(en(), INTENT_REQ, Language.EN)


def test_intended_meaning_allows_an_uncommon_sense_with_an_example() -> None:
    raw = en(**_with_extra_sense(1, 1, 2), occurrence_senses=[{"occurrence": 1, "sense": 2}])

    validate_result(raw, INTENT_REQ, Language.EN)


def test_intended_meaning_sense_needs_an_example_sentence() -> None:
    raw = en(**_with_extra_sense(1, 1, 1), occurrence_senses=[{"occurrence": 1, "sense": 2}])

    invalid(raw, INTENT_REQ, Language.EN, "occurrence 1 uses sense 2, which has no example")


def test_context_sentence_stays_mandatory_next_to_an_intended_meaning() -> None:
    request = EnrichmentRequest(term_text="run", occurrence_numbers=(1,), intent_numbers=(2,))

    invalid(en(), request, Language.EN, "occurrence 1 is missing from occurrence_senses")
