import json
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest

from app.domain.enrichment import (
    COLLOCATIONS_MAX,
    EXAMPLE_SENTENCES_MAX,
    INTERESTS_MAX,
    ApplyText,
    CefrLevel,
    EnrichmentErrorCode,
    EnrichmentInputError,
    EnrichmentPatch,
    EnrichmentRequest,
    EnrichmentValidationError,
    KeepText,
    ProposeMerge,
    Register,
    SensePatch,
    TriggerEffect,
    TriggerReason,
    ValidatedSentence,
    apply_enrichment_patch,
    day_start_utc,
    decide_text,
    enrichment_json_schema,
    estimate_cost,
    to_payload,
    trigger_effect,
    validate_result,
    validate_settings,
    validate_user_sentence,
)
from app.domain.terms import TermStatus, TermType

NO_OCCURRENCES = EnrichmentRequest(term_text="give up", occurrence_numbers=())
TWO_OCCURRENCES = EnrichmentRequest(term_text="give up", occurrence_numbers=(1, 2))


def _sense(definition: str = "to stop trying", *, common: bool = True) -> dict[str, Any]:
    return {
        "part_of_speech": "phrasal verb",
        "definition_en": definition,
        "translation_pt": "desistir",
        "is_common": common,
    }


def _response(**overrides: Any) -> dict[str, Any]:
    response: dict[str, Any] = {
        "recognized": True,
        "canonical_form": "give up",
        "is_spelling_correction": False,
        "term_type": "phrasal_verb",
        "ipa_us": "/ɡɪv ʌp/",  # noqa: RUF001
        "senses": [_sense(), _sense("to stop doing a habit")],
        "occurrence_senses": [],
        "inflections": ["gives up", "gave up", "given up", "giving up"],
        "register": "neutral",
        "cefr_level": "B1",
        "frequency": "very_common",
        "collocations": ["give up hope"],
        "synonyms": ["quit"],
        "antonyms": ["persist"],
        "common_confusions": [{"term": "give in", "explanation_pt": "ceder, não desistir"}],
        "example_sentences": [
            {"text": "Don't give up now.", "translation_pt": "Não desista agora.", "sense": 1},
            {"text": "She gave up smoking.", "translation_pt": "Ela parou de fumar.", "sense": 2},
            {
                "text": "He never gives it up.",
                "translation_pt": "Ele nunca larga isso.",
                "sense": 2,
            },
        ],
    }
    return response | overrides


def _validate(request: EnrichmentRequest = NO_OCCURRENCES, **overrides: Any) -> Any:
    return validate_result(json.dumps(_response(**overrides)), request)


def _invalid(request: EnrichmentRequest = NO_OCCURRENCES, **overrides: Any) -> str:
    with pytest.raises(EnrichmentValidationError) as exc:
        _validate(request, **overrides)
    return exc.value.message


# --- schema e validação da resposta (RN-001 a RN-004, RN-008) ---


def test_valid_response() -> None:
    result = _validate()

    assert result.recognized is True
    assert result.canonical_form == "give up"
    assert result.register_ == Register.NEUTRAL
    assert len(result.example_sentences) == 3


def test_unrecognized_minimal_response_is_valid() -> None:
    result = validate_result('{"recognized": false}', NO_OCCURRENCES)

    assert result.recognized is False
    assert result.canonical_form is None


def test_unrecognized_with_canonical_form_is_treated_as_spelling_correction() -> None:
    result = _validate(recognized=False, canonical_form="receive", is_spelling_correction=False)

    assert result.recognized is True
    assert result.is_spelling_correction is True


def test_unrecognized_with_canonical_form_still_requires_content() -> None:
    message = _invalid_raw({"recognized": False, "canonical_form": "receive"})

    assert "senses is required" in message


def _invalid_raw(raw: dict[str, Any]) -> str:
    with pytest.raises(EnrichmentValidationError) as exc:
        validate_result(json.dumps(raw), NO_OCCURRENCES)
    return exc.value.message


def test_malformed_json_is_rejected() -> None:
    with pytest.raises(EnrichmentValidationError, match="Invalid JSON"):
        validate_result('{"recognized": true', NO_OCCURRENCES)


def test_extra_field_is_rejected() -> None:
    assert "mnemonic_pt" in _invalid(mnemonic_pt="x")


def test_missing_content_when_recognized_lists_every_field() -> None:
    message = _invalid_raw({"recognized": True, "canonical_form": "give up"})

    assert "senses is required" in message
    assert "register is required" in message
    assert "example_sentences is required" in message


def test_too_long_definition_is_rejected() -> None:
    message = _invalid(senses=[_sense("x" * 301)])

    assert "senses.0.definition_en" in message


def test_strings_are_stripped_before_length_checks() -> None:
    result = _validate(canonical_form="  give up  ")

    assert result.canonical_form == "give up"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("register", "casual"),
        ("cefr_level", "D1"),
        ("frequency", "often"),
        ("term_type", "noun"),
    ],
)
def test_invalid_enum_is_rejected(field: str, value: str) -> None:
    assert field in _invalid(**{field: value})


def test_too_many_collocations_is_rejected() -> None:
    assert "collocations" in _invalid(collocations=["give up hope"] * (COLLOCATIONS_MAX + 1))


@pytest.mark.parametrize("count", [2, EXAMPLE_SENTENCES_MAX + 1])
def test_example_sentence_count_out_of_range_is_rejected(count: int) -> None:
    sentences = [{"text": "Don't give up.", "translation_pt": "Não desista.", "sense": 1}] * count

    assert "example_sentences" in _invalid(example_sentences=sentences)


def test_canonical_form_without_letters_is_rejected() -> None:
    assert "canonical_form must contain letters" in _invalid(canonical_form="!!!")


def test_no_common_sense_is_rejected() -> None:
    assert "is_common=true (got 0)" in _invalid(senses=[_sense(common=False)])


def test_more_than_five_common_senses_is_rejected() -> None:
    assert "(got 6)" in _invalid(senses=[_sense()] * 6)


def test_uncommon_sense_without_occurrence_is_rejected() -> None:
    message = _invalid(senses=[_sense(), _sense("to surrender", common=False)])

    assert "sense 2 has is_common=false but no occurrence uses it" in message


def test_uncommon_sense_used_by_occurrence_is_accepted_beyond_five() -> None:
    senses = [_sense()] * 5 + [_sense("to surrender", common=False)]
    occurrence_senses = [{"occurrence": 1, "sense": 6}, {"occurrence": 2, "sense": 1}]

    result = _validate(TWO_OCCURRENCES, senses=senses, occurrence_senses=occurrence_senses)

    assert len(result.senses) == 6


def test_common_senses_must_come_first() -> None:
    senses = [_sense("to surrender", common=False), _sense()]
    occurrence_senses = [{"occurrence": 1, "sense": 1}, {"occurrence": 2, "sense": 2}]

    message = _invalid(TWO_OCCURRENCES, senses=senses, occurrence_senses=occurrence_senses)

    assert "must come before" in message


def test_every_occurrence_with_sentence_gets_one_sense() -> None:
    result = _validate(
        TWO_OCCURRENCES,
        occurrence_senses=[{"occurrence": 1, "sense": 1}, {"occurrence": 2, "sense": 2}],
    )

    assert [(e.occurrence, e.sense) for e in result.occurrence_senses] == [(1, 1), (2, 2)]


@pytest.mark.parametrize(
    ("occurrence_senses", "expected"),
    [
        ([{"occurrence": 1, "sense": 1}], "occurrence 2 is missing"),
        (
            [{"occurrence": 1, "sense": 1}, {"occurrence": 1, "sense": 2}],
            "occurrence 1 appears more than once",
        ),
        (
            [
                {"occurrence": 1, "sense": 1},
                {"occurrence": 2, "sense": 1},
                {"occurrence": 3, "sense": 1},
            ],
            "references occurrence 3, which does not exist",
        ),
        (
            [{"occurrence": 1, "sense": 1}, {"occurrence": 2, "sense": 9}],
            "references sense 9, which does not exist",
        ),
    ],
)
def test_invalid_occurrence_senses_are_rejected(
    occurrence_senses: list[dict[str, int]], expected: str
) -> None:
    assert expected in _invalid(TWO_OCCURRENCES, occurrence_senses=occurrence_senses)


def test_occurrence_senses_may_be_omitted_without_occurrences() -> None:
    raw = _response()
    del raw["occurrence_senses"]

    result = validate_result(json.dumps(raw), NO_OCCURRENCES)

    assert result.occurrence_senses is None


def test_example_sentence_without_the_term_is_rejected() -> None:
    sentences = [
        *_response()["example_sentences"][:2],
        {"text": "It is raining today.", "translation_pt": "Está chovendo hoje.", "sense": 1},
    ]

    assert "example_sentences.2: must contain the term" in _invalid(example_sentences=sentences)


def test_example_sentence_with_inflected_form_is_accepted() -> None:
    sentences = [
        {"text": "They gave it up.", "translation_pt": "Eles largaram.", "sense": 2},
        {"text": "Giving up is easy.", "translation_pt": "Desistir é fácil.", "sense": 1},
        {"text": "I won’t give it up.", "translation_pt": "Não vou largar.", "sense": 2},  # noqa: RUF001
    ]

    _validate(example_sentences=sentences, inflections=["gave up", "giving up"])


def _with_sense(sense: Any) -> list[dict[str, Any]]:
    first, *rest = _response()["example_sentences"]
    return [{**first, "sense": sense}, *rest]


def test_example_sentence_sense_zero_is_rejected() -> None:
    assert "example_sentences.0.sense" in _invalid(example_sentences=_with_sense(0))


def test_example_sentence_without_sense_is_rejected() -> None:
    first, *rest = _response()["example_sentences"]
    del first["sense"]

    assert "example_sentences.0.sense" in _invalid(example_sentences=[first, *rest])


def test_example_sentence_with_missing_sense_is_rejected() -> None:
    assert "example_sentences.0: references sense 3, which does not exist" in _invalid(
        example_sentences=_with_sense(3)
    )


def test_example_sentence_senses_are_kept() -> None:
    result = _validate()

    assert [s.sense for s in result.example_sentences] == [1, 2, 2]


def test_errors_are_reported_together() -> None:
    message = _invalid(canonical_form="???", senses=[_sense(common=False)])

    assert "canonical_form" in message
    assert "is_common=true (got 0)" in message


def test_payload_excludes_control_fields_and_uses_register_alias() -> None:
    payload = to_payload(_validate())

    assert payload["register"] == "neutral"
    assert payload["canonical_form"] == "give up"
    assert payload["senses"][0]["translation_pt"] == "desistir"
    for field in ("recognized", "is_spelling_correction", "occurrence_senses", "example_sentences"):
        assert field not in payload


def test_json_schema_for_provider_is_inlined_and_without_null() -> None:
    schema = enrichment_json_schema()
    properties = schema["properties"]
    encoded = json.dumps(schema)

    assert "$ref" not in encoded
    assert "$defs" not in encoded
    assert '"null"' not in encoded
    assert "anyOf" not in encoded
    assert "register" in properties
    assert "register_" not in properties
    assert schema["required"] == ["recognized"]
    assert schema["additionalProperties"] is False
    assert properties["term_type"]["enum"][:2] == ["word", "phrasal_verb"]
    assert properties["frequency"]["enum"][0] == "very_common"
    sentences = properties["example_sentences"]
    assert (sentences["type"], sentences["minItems"], sentences["maxItems"]) == ("array", 3, 5)
    assert sorted(sentences["items"]["required"]) == ["sense", "text", "translation_pt"]
    assert sentences["items"]["properties"]["sense"] == {
        "type": "integer",
        "minimum": 1,
        "description": "1-based index in senses",
    }
    sense = properties["senses"]["items"]
    assert sense["type"] == "object"
    assert sorted(sense["required"]) == [
        "definition_en",
        "is_common",
        "part_of_speech",
        "translation_pt",
    ]


# --- texto do termo (RN-005 a RN-007) ---

OTHER_ID = uuid.uuid4()


def _decide(**overrides: Any) -> Any:
    fields: dict[str, Any] = {
        "current_text": "gave up",
        "current_normalized": "gave up",
        "text_confirmed": False,
        "canonical_form": "give up",
        "is_spelling_correction": False,
        "colliding_term_id": None,
    }
    return decide_text(**(fields | overrides))


def test_same_canonical_form_keeps_text() -> None:
    assert _decide(canonical_form="Give Up!", current_normalized="give up") == KeepText()


def test_lemma_is_applied() -> None:
    assert _decide() == ApplyText(display="give up", normalized="give up", corrected_from=None)


def test_spelling_correction_records_original_text() -> None:
    decision = _decide(
        current_text="Recieve",
        current_normalized="recieve",
        canonical_form="receive",
        is_spelling_correction=True,
    )

    assert decision == ApplyText(display="receive", normalized="receive", corrected_from="Recieve")


def test_collision_proposes_merge() -> None:
    assert _decide(colliding_term_id=OTHER_ID) == ProposeMerge(OTHER_ID)


@pytest.mark.parametrize("colliding", [None, OTHER_ID])
def test_confirmed_text_is_kept(colliding: uuid.UUID | None) -> None:
    assert _decide(text_confirmed=True, colliding_term_id=colliding) == KeepText()


# --- gatilhos (RN-010, RN-011, RN-013) ---

ALL_REASONS = list(TriggerReason)
AUTOMATIC = [TriggerReason.NEW_OCCURRENCE, TriggerReason.TEXT_EDITED]


@pytest.mark.parametrize("reason", ALL_REASONS)
@pytest.mark.parametrize("edited", [False, True])
def test_pending_keeps_position(reason: TriggerReason, edited: bool) -> None:
    assert trigger_effect(TermStatus.PENDING, edited, reason) == TriggerEffect.NONE


@pytest.mark.parametrize("reason", ALL_REASONS)
@pytest.mark.parametrize("edited", [False, True])
def test_enriching_flags_one_extra_processing(reason: TriggerReason, edited: bool) -> None:
    assert (
        trigger_effect(TermStatus.ENRICHING, edited, reason)
        == TriggerEffect.FLAG_REPROCESS_REQUESTED
    )


@pytest.mark.parametrize("reason", AUTOMATIC)
def test_ready_with_edits_only_flags_new_context_on_automatic_trigger(
    reason: TriggerReason,
) -> None:
    assert trigger_effect(TermStatus.READY, True, reason) == TriggerEffect.FLAG_NEW_CONTEXT


@pytest.mark.parametrize(
    "reason", [TriggerReason.MERGE, TriggerReason.MANUAL, TriggerReason.PROMPT_UPGRADE]
)
def test_ready_with_edits_is_enqueued_on_merge_or_manual(reason: TriggerReason) -> None:
    assert trigger_effect(TermStatus.READY, True, reason) == TriggerEffect.ENQUEUE


@pytest.mark.parametrize("reason", ALL_REASONS)
def test_ready_without_edits_is_enqueued(reason: TriggerReason) -> None:
    assert trigger_effect(TermStatus.READY, False, reason) == TriggerEffect.ENQUEUE


@pytest.mark.parametrize("status", [TermStatus.FAILED, TermStatus.UNRECOGNIZED])
@pytest.mark.parametrize("reason", ALL_REASONS)
@pytest.mark.parametrize("edited", [False, True])
def test_failed_and_unrecognized_are_enqueued(
    status: TermStatus, reason: TriggerReason, edited: bool
) -> None:
    assert trigger_effect(status, edited, reason) == TriggerEffect.ENQUEUE


# --- custo e dia (RN-014, RN-016) ---


def test_estimate_cost() -> None:
    cost = estimate_cost(1500, 1500, Decimal("0.10"), Decimal("0.40"))

    assert cost == Decimal("0.00075")


def test_estimate_cost_rounds_to_eight_places() -> None:
    cost = estimate_cost(1, 0, Decimal("0.10"), Decimal("0.40"))

    assert cost == Decimal("0.00000010")


@pytest.mark.parametrize(("input_tokens", "output_tokens"), [(None, None), (None, 0), (0, None)])
def test_estimate_cost_without_tokens_is_zero(
    input_tokens: int | None, output_tokens: int | None
) -> None:
    assert estimate_cost(input_tokens, output_tokens, Decimal("0.10"), Decimal("0.40")) == 0


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        (datetime(2026, 12, 3, 2, 59, tzinfo=UTC), datetime(2026, 12, 2, 3, tzinfo=UTC)),
        (datetime(2026, 12, 3, 3, 0, tzinfo=UTC), datetime(2026, 12, 3, 3, tzinfo=UTC)),
        (datetime(2026, 12, 3, 23, 0, tzinfo=UTC), datetime(2026, 12, 3, 3, tzinfo=UTC)),
    ],
)
def test_day_starts_at_midnight_in_brasilia(now: datetime, expected: datetime) -> None:
    assert day_start_utc(now) == expected


def test_day_start_requires_timezone() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        day_start_utc(datetime(2026, 12, 3, 12))


# --- configurações (RF-017) ---


def _settings(**overrides: Any) -> Any:
    fields: dict[str, Any] = {
        "cefr_level": "B2",
        "interests": "  software, cycling  ",
        "daily_cost_limit_usd": Decimal("0.5"),
    }
    return validate_settings(**(fields | overrides))


def test_valid_settings_are_normalized() -> None:
    settings = _settings()

    assert settings.cefr_level == CefrLevel.B2
    assert settings.interests == "software, cycling"
    assert settings.daily_cost_limit_usd == Decimal("0.50")


@pytest.mark.parametrize("interests", [None, "", "   "])
def test_empty_interests_become_none(interests: str | None) -> None:
    assert _settings(interests=interests).interests is None


@pytest.mark.parametrize("limit", ["0", "0.00", "10", "10.00", "1.000"])
def test_cost_limit_bounds_are_accepted(limit: str) -> None:
    _settings(daily_cost_limit_usd=Decimal(limit))


@pytest.mark.parametrize(
    ("overrides", "code", "field", "max_"),
    [
        ({"cefr_level": "D1"}, EnrichmentErrorCode.INVALID_CEFR, "cefr_level", None),
        ({"cefr_level": "b1"}, EnrichmentErrorCode.INVALID_CEFR, "cefr_level", None),
        (
            {"interests": "x" * (INTERESTS_MAX + 1)},
            EnrichmentErrorCode.TOO_LONG,
            "interests",
            INTERESTS_MAX,
        ),
        *[
            (
                {"daily_cost_limit_usd": Decimal(value)},
                EnrichmentErrorCode.INVALID_COST_LIMIT,
                "daily_cost_limit_usd",
                None,
            )
            for value in ["-0.01", "10.01", "0.001", "NaN", "Infinity"]
        ],
    ],
)
def test_invalid_settings_are_rejected(
    overrides: dict[str, Any], code: EnrichmentErrorCode, field: str, max_: int | None
) -> None:
    with pytest.raises(EnrichmentInputError) as exc:
        _settings(**overrides)

    assert (exc.value.code, exc.value.field, exc.value.max) == (code, field, max_)


def test_interests_at_limit_are_accepted() -> None:
    assert _settings(interests="x" * INTERESTS_MAX).interests == "x" * INTERESTS_MAX


# --- edição do enriquecimento e frases próprias (RF-007, RF-008) ---


def _payload() -> dict[str, Any]:
    return to_payload(_validate())


def test_patch_updates_only_given_fields_and_keeps_original() -> None:
    original = _payload()

    updated = apply_enrichment_patch(
        original,
        EnrichmentPatch(
            senses=(SensePatch(1, translation_pt="  largar "),),
            ipa="",
            term_type=TermType.IDIOM,
            register=Register.SLANG,
        ),
    )

    assert updated["senses"][1]["translation_pt"] == "largar"
    assert updated["senses"][1]["definition_en"] == original["senses"][1]["definition_en"]
    assert (updated["ipa_us"], updated["term_type"], updated["register"]) == ("", "idiom", "slang")
    assert original["senses"][1]["translation_pt"] == "desistir"


@pytest.mark.parametrize(
    ("patch", "code", "field", "max_length"),
    [
        (EnrichmentPatch(senses=(SensePatch(2),)), "invalid_sense", "senses", None),
        (EnrichmentPatch(senses=(SensePatch(-1),)), "invalid_sense", "senses", None),
        (
            EnrichmentPatch(senses=(SensePatch(0, definition_en=" "),)),
            "field_required",
            "definition_en",
            300,
        ),
        (
            EnrichmentPatch(senses=(SensePatch(0, translation_pt="x" * 201),)),
            "too_long",
            "translation_pt",
            200,
        ),
        (EnrichmentPatch(ipa="x" * 201), "too_long", "ipa", 200),
    ],
)
def test_patch_validation(
    patch: EnrichmentPatch, code: str, field: str, max_length: int | None
) -> None:
    with pytest.raises(EnrichmentInputError) as exc:
        apply_enrichment_patch(_payload(), patch)

    assert (exc.value.code, exc.value.field, exc.value.max) == (code, field, max_length)


def test_user_sentence_is_stripped_and_empty_translation_is_null() -> None:
    assert validate_user_sentence("  I gave up. ", "  ") == ValidatedSentence("I gave up.", None)


@pytest.mark.parametrize(
    ("text", "translation", "code", "field"),
    [
        (" ", None, "sentence_required", "text"),
        ("x" * 301, None, "too_long", "text"),
        ("ok", "x" * 301, "too_long", "translation_pt"),
    ],
)
def test_user_sentence_validation(
    text: str, translation: str | None, code: str, field: str
) -> None:
    with pytest.raises(EnrichmentInputError) as exc:
        validate_user_sentence(text, translation)

    assert (exc.value.code, exc.value.field) == (code, field)
