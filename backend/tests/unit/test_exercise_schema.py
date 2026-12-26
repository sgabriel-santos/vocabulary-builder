import json
from typing import Any

import pytest

from app.domain.exercise_schema import (
    ExerciseValidationError,
    distractors_json_schema,
    gap_sentence_json_schema,
    validate_distractors,
    validate_gap_sentence,
)
from app.domain.languages import Language

EN, KO = Language.EN, Language.KO


def dist(*items: str, **extra: Any) -> str:
    return json.dumps({"distractors": list(items), **extra})


def check_d(raw: str) -> list[str]:
    return validate_distractors(raw, term_text="envy", translations=["ciúme, inveja", "cobiça"])


def test_distractors_valid() -> None:
    assert check_d(dist("tristeza", "orgulho", "raiva")) == ["tristeza", "orgulho", "raiva"]


@pytest.mark.parametrize(
    "raw",
    [
        dist("a", "b"),
        dist("a", "b", "c", "d"),
        dist("tristeza", "Tristeza", "raiva"),
        dist("tristeza", "raiva", "cobiça"),
        dist("tristeza", "raiva", "inveja"),
        dist("tristeza", "raiva", "Envy"),
        "not json",
        dist("a", "b", "c", extra=1),
        dist("a", "b", ""),
        dist("tristeza, mágoa", "orgulho", "raiva"),
        dist("tristeza", "orgulho; vaidade", "raiva"),
    ],
)
def test_distractors_invalid(raw: str) -> None:
    with pytest.raises(ExerciseValidationError):
        check_d(raw)


def test_distractors_much_shorter_than_the_correct_option_are_rejected() -> None:
    translations = ["ter condições financeiras ou tempo para algo, bancar"]

    with pytest.raises(ExerciseValidationError, match="length gives the answer away"):
        validate_distractors(
            dist("imaginar", "completar", "agradecer"),
            term_text="afford",
            translations=translations,
        )

    options = ["encontrar uma solução para um problema", "pedir ajuda a alguém de confiança"]
    assert validate_distractors(
        dist(*options, "agradecer"), term_text="afford", translations=translations
    ) == [*options, "agradecer"]


def test_distractors_much_longer_than_the_correct_option_are_rejected() -> None:
    with pytest.raises(ExerciseValidationError, match="length gives the answer away"):
        check_d(dist("vontade de rir sem parar", "medo de falar em público", "raiva"))


def gap(
    sentence: str = "Don't give it up now",
    parts: list[str] | None = None,
    **over: Any,
) -> str:
    data: dict[str, Any] = {
        "sentence": sentence,
        "parts": parts if parts is not None else ["give", "up"],
        "translation_pt": "Não desista agora",
        "translation_term": "desista",
        "dictionary_form": "give up",
        "other_forms": ["gave up", "giving up"],
    }
    data.update(over)
    return json.dumps(data)


def check_g(raw: str, existing: list[str] | None = None, language: Language = EN):
    return validate_gap_sentence(
        raw,
        language=language,
        term_text="give up",
        canonical_form="give up",
        existing_sentences=existing or [],
    )


def test_gap_two_parts() -> None:
    v = check_g(gap())
    assert v.parts == ((6, 10), (14, 16))
    assert v.other_forms == ("gave up", "giving up")
    s, e = v.translation_highlight
    assert v.translation_pt[s:e] == "desista"


def test_gap_one_and_three_parts() -> None:
    assert check_g(gap("Never give up.", ["give up"])).parts == ((6, 13),)
    three = check_g(gap("I will not give it up", ["will", "give", "up"]))
    assert len(three.parts) == 3


def test_gap_part_inside_word_does_not_count() -> None:
    with pytest.raises(ExerciseValidationError, match=r"parts\[1\] not found"):
        check_g(gap("Don't give the cup", ["give", "up"]))


def test_gap_out_of_order() -> None:
    with pytest.raises(ExerciseValidationError, match="not found"):
        check_g(gap(parts=["up", "give"]))


def test_gap_korean_substring() -> None:
    raw = gap("저는 포기했어요.", ["포기했어요"], dictionary_form="포기하다")
    v = validate_gap_sentence(
        raw,
        language=KO,
        term_text="포기하다",
        canonical_form="포기하다",
        existing_sentences=[],
    )
    assert v.parts == ((3, 8),)


def check_ko(sentence: str, parts: list[str], term: str) -> object:
    raw = gap(sentence, parts, dictionary_form=term, translation_pt="x", translation_term="x")
    return validate_gap_sentence(
        raw, language=KO, term_text=term, canonical_form=term, existing_sentences=[]
    )


@pytest.mark.parametrize(
    ("sentence", "parts", "term"),
    [
        ("이 가방이 제 마음에 쏙 들어요.", ["마음에", "들어요"], "마음에 들다"),
        ("음악을 들어요.", ["들어요"], "듣다"),  # irregular: 듣 → 들
        ("오늘은 정말 더워요.", ["더워요"], "덥다"),  # irregular: 덥 → 더
        ("저는 잘 몰라요.", ["몰라요"], "모르다"),
    ],
)
def test_gap_korean_forms_of_the_term(sentence: str, parts: list[str], term: str) -> None:
    check_ko(sentence, parts, term)


@pytest.mark.parametrize(
    ("sentence", "parts", "term", "foreign"),
    [
        ("이 가방이 제 마음에 쏙 들어요.", ["마음에 쏙 들어요"], "마음에 들다", "쏙"),
        ("할 일이 많아서 정신이 없어요.", ["정신이 없어요"], "바쁘다", "정신이"),
    ],
)
def test_gap_korean_word_outside_the_term(
    sentence: str, parts: list[str], term: str, foreign: str
) -> None:
    with pytest.raises(ExerciseValidationError, match=foreign):
        check_ko(sentence, parts, term)


def check_en(sentence: str, parts: list[str], term: str) -> object:
    raw = gap(sentence, parts, dictionary_form=term, translation_pt="x", translation_term="x")
    return validate_gap_sentence(
        raw, language=EN, term_text=term, canonical_form=term, existing_sentences=[]
    )


@pytest.mark.parametrize(
    ("sentence", "parts", "term"),
    [
        ("Just go with the flow.", ["go with the flow"], "go with the flow"),
        ("She went with the flow.", ["went with the flow"], "go with the flow"),
        ("Make your mind up soon.", ["Make", "mind", "up"], "make up one's mind"),
        ("He made up his mind.", ["made up", "mind"], "make up one's mind"),
        ("We drank tea.", ["drank"], "drink"),
    ],
)
def test_gap_english_hides_the_whole_term(sentence: str, parts: list[str], term: str) -> None:
    check_en(sentence, parts, term)


def test_gap_english_missing_last_word() -> None:
    with pytest.raises(ExerciseValidationError, match="'flow'"):
        check_en("Just go with the flow.", ["go", "with", "the"], "go with the flow")


def test_gap_highlight_keeps_original_offsets() -> None:
    v = check_g(gap(translation_pt="Straße: não DESISTA", translation_term="desista"))
    s, e = v.translation_highlight
    assert v.translation_pt[s:e] == "DESISTA"


def test_gap_whole_sentence() -> None:
    with pytest.raises(ExerciseValidationError, match="whole sentence"):
        check_g(gap("Give up", ["Give up"], dictionary_form="give up"))


@pytest.mark.parametrize(
    "raw",
    [
        gap(translation_term="abandonar"),
        gap(dictionary_form="quit"),
        gap(parts=["give", "it", "up", "now"]),
        gap(parts=[]),
        gap(extra="x"),
        "{",
    ],
)
def test_gap_invalid(raw: str) -> None:
    with pytest.raises(ExerciseValidationError):
        check_g(raw)


def test_gap_repeated_sentence() -> None:
    with pytest.raises(ExerciseValidationError, match="repeats"):
        check_g(gap(), existing=["don't GIVE it up now!"])


def test_dictionary_form_may_be_term_text() -> None:
    v = validate_gap_sentence(
        gap(dictionary_form="giving up"),
        language=EN,
        term_text="giving up",
        canonical_form="give up",
        existing_sentences=[],
    )
    assert v.parts


def test_schemas_have_no_ref() -> None:
    for schema in (distractors_json_schema(), gap_sentence_json_schema()):
        assert "$ref" not in json.dumps(schema)
        assert "$defs" not in schema
