import json
import random
import uuid
from typing import Any

import pytest

from app.domain.enrichment_schema import RESULT_MODELS, enrichment_json_schema
from app.domain.languages import Language
from app.domain.llm_schema import simplify_json_schema
from app.domain.practice import (
    ATTEMPT_TEXT_MAX,
    DrawCandidate,
    EvaluationValidationError,
    Naturalness,
    PracticeErrorCode,
    PracticeInputError,
    RecordingFormat,
    RecordingUnsupported,
    TermVerdict,
    draw_terms,
    evaluation_json_schema,
    matches_signature,
    parse_recording_mime,
    recording_key,
    validate_attempt_text,
    validate_evaluation,
    weighted_sample,
)
from app.domain.review import Mastery


def _cands(n: int, mastery: Mastery = Mastery.REVIEW) -> list[DrawCandidate]:
    return [DrawCandidate(uuid.uuid4(), mastery) for _ in range(n)]


def _rng(seed: int) -> random.Random:
    return random.Random(seed)  # noqa: S311 - sorteio reproduzível, não segredo


def _ids(picked: list[DrawCandidate]) -> list[uuid.UUID]:
    return [c.term_id for c in picked]


# --- Sorteio ---


@pytest.mark.parametrize("seed", range(20))
def test_draw_never_repeats_a_term(seed: int) -> None:
    candidates = _cands(6)

    picked = draw_terms(candidates, 4, set(), set(), _rng(seed))

    assert len(picked) == 4
    assert len(set(_ids(picked))) == 4


def test_draw_ignores_duplicated_candidates() -> None:
    candidate = DrawCandidate(uuid.uuid4(), Mastery.LEECH)

    picked = draw_terms([candidate, candidate], 2, set(), set(), _rng(1))

    assert picked == [candidate]


def test_draw_respects_exclude() -> None:
    candidates = _cands(5)
    excluded = {c.term_id for c in candidates[:3]}

    for seed in range(20):
        picked = draw_terms(candidates, 4, set(), excluded, _rng(seed))
        assert set(_ids(picked)) == {c.term_id for c in candidates[3:]}


def test_draw_completes_with_recent_terms_when_missing() -> None:
    fresh, recent = _cands(2), _cands(3)

    picked = draw_terms(fresh + recent, 3, {c.term_id for c in recent}, set(), _rng(7))

    assert set(picked[:2]) == set(fresh)
    assert picked[2] in recent


@pytest.mark.parametrize("seed", range(20))
def test_draw_never_uses_recent_terms_when_enough_fresh(seed: int) -> None:
    fresh, recent = _cands(4), _cands(4, Mastery.LEECH)

    picked = draw_terms(fresh + recent, 3, {c.term_id for c in recent}, set(), _rng(seed))

    assert set(picked) <= set(fresh)


def test_draw_returns_fewer_when_candidates_are_missing() -> None:
    candidates = _cands(2)

    picked = draw_terms(candidates, 4, set(), set(), _rng(3))

    assert set(picked) == set(candidates)


def test_draw_with_no_candidates_is_empty() -> None:
    assert draw_terms([], 3, set(), set(), _rng(3)) == []


def test_draw_skips_new_terms() -> None:
    new = DrawCandidate(uuid.uuid4(), Mastery.NEW)
    review = DrawCandidate(uuid.uuid4(), Mastery.REVIEW)

    assert draw_terms([new, review], 2, set(), set(), _rng(3)) == [review]


def test_weighted_sample_with_zero_k_is_empty() -> None:
    assert weighted_sample(_cands(3), 0, _rng(1)) == []


def test_leech_is_drawn_about_three_times_more_than_mastered() -> None:
    leech = DrawCandidate(uuid.uuid4(), Mastery.LEECH)
    mastered = DrawCandidate(uuid.uuid4(), Mastery.MASTERED)
    rng = _rng(42)

    leech_wins = sum(
        draw_terms([leech, mastered], 1, set(), set(), rng) == [leech] for _ in range(10_000)
    )

    ratio = leech_wins / (10_000 - leech_wins)
    assert ratio == pytest.approx(3, rel=0.1)


# --- Texto da tentativa ---


@pytest.mark.parametrize("text", ["", "   "])
def test_attempt_text_is_required(text: str) -> None:
    with pytest.raises(PracticeInputError) as exc:
        validate_attempt_text(text)

    assert (exc.value.code, exc.value.field, exc.value.max) == (
        PracticeErrorCode.TEXT_REQUIRED,
        "text",
        ATTEMPT_TEXT_MAX,
    )


def test_attempt_text_accepts_the_limit_after_strip() -> None:
    text = "a" * ATTEMPT_TEXT_MAX

    assert validate_attempt_text(f"  {text}\n") == text


def test_attempt_text_over_the_limit_is_too_long() -> None:
    with pytest.raises(PracticeInputError) as exc:
        validate_attempt_text("a" * (ATTEMPT_TEXT_MAX + 1))

    assert (exc.value.code, exc.value.field, exc.value.max) == (
        PracticeErrorCode.TOO_LONG,
        "text",
        400,
    )


# --- Avaliação ---


def _assessment(term: int, verdict: str = "good", **overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {"term": term, "verdict": verdict, "sense_used": "to stop trying"}
    if verdict != "good":
        base["explanation_pt"] = "Uso estranho aqui."
    return base | overrides


def _evaluation(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "terms": [_assessment(1), _assessment(2)],
        "corrections": [],
        "suggested_text": "I gave up because I was grumpy.",
        "naturalness": "natural",
        "comment_pt": "Muito bom.",
    }
    return base | overrides


def _validate(term_count: int = 2, **overrides: Any) -> Any:
    return validate_evaluation(json.dumps(_evaluation(**overrides)), term_count)


def test_valid_evaluation_returns_terms_in_order() -> None:
    evaluation = _validate(
        terms=[_assessment(2, "wrong", sense_used=None), _assessment(1)],
        corrections=[
            {"original": "gived", "corrected": "gave", "explanation_pt": "Passado irregular."}
        ],
        naturalness="awkward",
    )

    assert [t.term for t in evaluation.terms] == [1, 2]
    assert evaluation.terms[1].verdict == TermVerdict.WRONG
    assert evaluation.terms[1].sense_used is None
    assert evaluation.naturalness == Naturalness.AWKWARD
    assert evaluation.corrections[0].corrected == "gave"


def test_blank_optional_texts_become_none_and_strings_are_stripped() -> None:
    evaluation = _validate(
        terms=[_assessment(1, sense_used="  "), _assessment(2)], comment_pt="  Bom.  "
    )

    assert evaluation.terms[0].sense_used is None
    assert evaluation.comment_pt == "Bom."


@pytest.mark.parametrize(
    ("terms", "message"),
    [
        ([_assessment(1)], "term 2 is missing from terms"),
        ([_assessment(1), _assessment(1)], "term 1 appears more than once"),
        ([_assessment(1), _assessment(3)], "term 3 does not exist"),
        (
            [_assessment(1), {"term": 2, "verdict": "awkward"}],
            "terms.1: explanation_pt is required when verdict is awkward",
        ),
        (
            [_assessment(1), {"term": 2, "verdict": "wrong", "explanation_pt": " "}],
            "terms.1: explanation_pt is required when verdict is wrong",
        ),
    ],
)
def test_cross_check_failures(terms: list[dict[str, Any]], message: str) -> None:
    with pytest.raises(EvaluationValidationError, match=message):
        _validate(terms=terms)


def test_more_than_three_corrections_is_invalid() -> None:
    correction = {"original": "a", "corrected": "b", "explanation_pt": "c"}

    with pytest.raises(EvaluationValidationError, match="corrections"):
        _validate(corrections=[correction] * 4)


def test_invalid_naturalness_is_invalid() -> None:
    with pytest.raises(EvaluationValidationError, match="naturalness"):
        _validate(naturalness="weird")


def test_extra_field_is_invalid() -> None:
    with pytest.raises(EvaluationValidationError, match="score"):
        _validate(score=10)


def test_malformed_json_is_invalid() -> None:
    with pytest.raises(EvaluationValidationError) as exc:
        validate_evaluation("{not json", 2)

    assert exc.value.message


def test_evaluation_schema_for_provider_is_inlined_and_without_null() -> None:
    schema = evaluation_json_schema()
    encoded = json.dumps(schema)

    assert "$ref" not in encoded
    assert "$defs" not in encoded
    assert '"null"' not in encoded
    assert "anyOf" not in encoded
    assert schema["additionalProperties"] is False
    assert sorted(schema["required"]) == [
        "comment_pt",
        "corrections",
        "naturalness",
        "suggested_text",
        "terms",
    ]
    term = schema["properties"]["terms"]["items"]
    assert sorted(term["required"]) == ["term", "verdict"]
    assert term["properties"]["verdict"]["enum"] == ["good", "awkward", "wrong"]
    assert schema["properties"]["corrections"]["maxItems"] == 3


def test_enrichment_schema_still_uses_the_shared_helper() -> None:
    expected = simplify_json_schema(RESULT_MODELS[Language.EN].model_json_schema(by_alias=True))

    assert enrichment_json_schema(Language.EN) == expected


# --- Gravação ---


@pytest.mark.parametrize(
    ("content_type", "expected"),
    [
        ("audio/mp4", RecordingFormat.MP4),
        ("audio/webm;codecs=opus", RecordingFormat.WEBM),
        ("Audio/WebM; codecs=opus", RecordingFormat.WEBM),
        ("audio/ogg", RecordingFormat.OGG),
    ],
)
def test_parse_recording_mime(content_type: str, expected: RecordingFormat) -> None:
    assert parse_recording_mime(content_type) == expected


@pytest.mark.parametrize("content_type", ["audio/mpeg", "text/html", "", None])
def test_parse_recording_mime_rejects_other_types(content_type: str | None) -> None:
    with pytest.raises(RecordingUnsupported):
        parse_recording_mime(content_type)


SAMPLES = {
    RecordingFormat.MP4: b"\x00\x00\x00\x1cftypM4A " + b"\x00" * 16,
    RecordingFormat.WEBM: b"\x1a\x45\xdf\xa3" + b"\x00" * 16,
    RecordingFormat.OGG: b"OggS" + b"\x00" * 16,
}


@pytest.mark.parametrize("mime", list(RecordingFormat))
def test_signature_matches_only_its_own_format(mime: RecordingFormat) -> None:
    for sample_mime, data in SAMPLES.items():
        assert matches_signature(mime, data) is (sample_mime == mime)


@pytest.mark.parametrize("mime", list(RecordingFormat))
def test_signature_rejects_random_and_short_bytes(mime: RecordingFormat) -> None:
    assert not matches_signature(mime, _rng(5).randbytes(64))
    assert not matches_signature(mime, b"")


@pytest.mark.parametrize(
    ("mime", "extension"),
    [("audio/mp4", "m4a"), ("audio/webm", "webm"), ("audio/ogg", "ogg")],
)
def test_recording_key_uses_the_format_extension(mime: str, extension: str) -> None:
    user_id, recording_id = uuid.uuid4(), uuid.uuid4()

    assert recording_key(user_id, recording_id, mime) == (
        f"recordings/{user_id}/{recording_id}.{extension}"
    )
