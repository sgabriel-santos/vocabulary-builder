import unicodedata

import pytest

from app.domain.exercises import (
    Availability,
    ExerciseConfig,
    GapResult,
    Segment,
    check_gap,
    choose_exercise,
    correct_option,
    desired_exercise,
    expected_display,
    gap_segments,
    hint_mask,
    in_steps,
    normalize_answer,
    osa_distance,
    shuffled_options,
    suggest_choice,
    tier,
)
from app.domain.languages import Language
from app.domain.review import ExerciseType, Phase, Rating, SenseContent

CFG = ExerciseConfig()
ALL = Availability(distractors=True, listening=True, gap=True)
NONE = Availability(distractors=False, listening=False, gap=False)
EN, KO = Language.EN, Language.KO
ET = ExerciseType


@pytest.mark.parametrize(
    ("reps", "stability", "expected"),
    [(0, 30.0, 1), (3, None, 1), (3, 6.9, 1), (3, 7.0, 2), (3, 13.9, 2), (3, 14.0, 3)],
)
def test_tier(reps: int, stability: float | None, expected: int) -> None:
    assert tier(reps, stability, CFG) == expected


def test_tier_uses_configured_thresholds() -> None:
    cfg = ExerciseConfig(tier2_days=3, tier3_days=10)
    assert tier(3, 5.0, cfg) == 2
    assert tier(3, 10.0, cfg) == 3
    assert tier(3, 5.0, CFG) == 1


@pytest.mark.parametrize(
    ("last", "expected"),
    [
        (None, ET.LISTENING),
        (ET.LISTENING, ET.RECOGNITION),
        (ET.RECOGNITION, ET.LISTENING),
        (ET.MULTIPLE_CHOICE, ET.LISTENING),
    ],
)
def test_tier2_alternates(last: ExerciseType | None, expected: ExerciseType) -> None:
    assert desired_exercise(2, last) == expected
    assert choose_exercise(2, last, ALL) == expected


def test_tiers_1_and_3() -> None:
    assert choose_exercise(1, None, ALL) == ET.MULTIPLE_CHOICE
    assert choose_exercise(3, ET.GAP, ALL) == ET.GAP


@pytest.mark.parametrize("tier_", [1, 2, 3])
@pytest.mark.parametrize("last", [None, ET.LISTENING, ET.RECOGNITION, ET.GAP, ET.MULTIPLE_CHOICE])
def test_unavailable_falls_back_to_recognition(tier_: int, last: ExerciseType | None) -> None:
    assert choose_exercise(tier_, last, NONE) == ET.RECOGNITION


def test_in_steps() -> None:
    assert in_steps(0, Phase.REVIEW)
    assert in_steps(2, Phase.LEARNING)
    assert in_steps(2, Phase.RELEARNING)
    assert not in_steps(2, Phase.REVIEW)


SENSES = [SenseContent("v", "d0", "desistir"), SenseContent("v", "d1", "entregar")]


def test_correct_option() -> None:
    assert correct_option(SENSES, 1) == "entregar"
    assert correct_option(SENSES, None) == "desistir"


@pytest.mark.parametrize(
    ("translation", "expected"),
    [
        ("esperar, aguardar", "esperar"),
        ("agradar; cair no agrado de", "agradar"),
        ("seguir o fluxo, deixar as coisas acontecerem", "seguir o fluxo"),
        ("poder se dar ao luxo de / poder arcar com", "poder se dar ao luxo de"),
        ("beber", "beber"),
        (", estranho", ", estranho"),
        ("cansado(a)", "cansado"),
        ("cansado (a), exausto (a)", "cansado"),
        ("dar (algo, um presente) a alguém", "dar a alguém"),
        ("(a)", "(a)"),
    ],
)
def test_correct_option_uses_first_alternative(translation: str, expected: str) -> None:
    assert correct_option([SenseContent("v", "d", translation)], None) == expected


def test_shuffled_options() -> None:
    d = ["a", "b", "c"]
    first, idx = shuffled_options("certa", d, "seed")
    assert shuffled_options("certa", d, "seed") == (first, idx)
    assert len(first) == 4
    assert first[idx] == "certa"
    orders = {tuple(shuffled_options("certa", d, f"s{i}")[0]) for i in range(20)}
    assert len(orders) > 1


def test_suggest_choice() -> None:
    assert suggest_choice(False, True) == Rating.AGAIN
    assert suggest_choice(False, False) == Rating.AGAIN
    assert suggest_choice(True, True) == Rating.GOOD
    assert suggest_choice(True, False) == Rating.HARD


GIVE_UP_OTHERS = ["give up", "gave up", "giving up", "gives up", "given up"]


def en(answer: list[str], *, hint: bool = False, steps: bool = False, expected=None, others=None):
    return check_gap(
        expected or ["gave", "up"],
        others or GIVE_UP_OTHERS,
        answer,
        hint_used=hint,
        steps=steps,
        language=EN,
    )


def test_gap_exact() -> None:
    c = en(["gave", "up"])
    assert (c.result, c.suggested) == (GapResult.CORRECT, Rating.GOOD)


def test_gap_exact_with_hint() -> None:
    assert en(["gave", "up"], hint=True).suggested == Rating.HARD
    assert en(["gave", "up"], hint=True, steps=True).suggested == Rating.GOOD


def test_gap_other_form() -> None:
    for answer in (["give", "up"], ["giving", "up"]):
        c = en(answer)
        assert (c.result, c.suggested) == (GapResult.CLOSE_FORM, Rating.HARD)
    assert en(["giving", "up"], steps=True).suggested == Rating.GOOD


def test_gap_typo() -> None:
    c = en(["gave", "uo"])
    assert (c.result, c.suggested) == (GapResult.CLOSE_TYPO, Rating.HARD)
    assert en(["gave", "uo"], steps=True).suggested == Rating.GOOD


def test_gap_wrong_and_blank() -> None:
    assert en(["quit", "up"]).suggested == Rating.AGAIN
    assert en([""]).result == GapResult.WRONG
    assert en(["", ""]).suggested == Rating.AGAIN
    assert en(["gave", "up", "x"]).result == GapResult.WRONG


def test_gap_normalization() -> None:
    assert en(["  GAVE ", "Up!"]).result == GapResult.CORRECT
    c = check_gap(["don\u2019t"], [], ["don't"], hint_used=False, steps=False, language=EN)
    assert c.result == GapResult.CORRECT


def test_gap_short_word_has_no_typo_tolerance() -> None:
    c = check_gap(["ran"], [], ["rna"], hint_used=False, steps=False, language=EN)
    assert c.suggested == Rating.AGAIN


def test_gap_transposition_and_two_edits() -> None:
    one = check_gap(["gave"], [], ["gaev"], hint_used=False, steps=False, language=EN)
    assert one.result == GapResult.CLOSE_TYPO
    two = check_gap(["gave"], [], ["gaex"], hint_used=False, steps=False, language=EN)
    assert two.result == GapResult.WRONG


def ko(answer: list[str], expected: list[str], others: list[str] | None = None):
    return check_gap(expected, others or [], answer, hint_used=False, steps=False, language=KO)


def test_gap_korean() -> None:
    exp = ["포기했어요"]
    assert ko(["포기했어요"], exp).result == GapResult.CORRECT
    assert ko(["포기하다"], exp, ["포기하다"]).result == GapResult.CLOSE_FORM
    assert ko(["포기햇어요"], exp).result == GapResult.CLOSE_TYPO
    assert ko(["포기먹어요"], exp).result == GapResult.WRONG
    assert ko(["pogihaesseoyo"], exp).result == GapResult.WRONG


def test_gap_korean_multi_part_close_form() -> None:
    result = ko(["안", "들었어요"], ["안", "들어요"], ["안 들었어요"])
    assert result.result == GapResult.CLOSE_FORM
    assert result.suggested == Rating.HARD


def test_gap_korean_single_syllable_no_typo() -> None:
    assert ko(["강"], ["갈"]).result == GapResult.WRONG


def test_gap_korean_spacing_and_nfc() -> None:
    assert ko(["안들어요"], ["안 들어요"]).result == GapResult.CORRECT
    jamo = unicodedata.normalize("NFD", "포기했어요")
    assert jamo != "포기했어요"
    assert ko([jamo], ["포기했어요"]).result == GapResult.CORRECT


def test_normalize_answer() -> None:
    assert normalize_answer("Give,  up.", EN) == "give up"
    assert normalize_answer("안 들어요", KO) == "안들어요"


def test_osa_distance() -> None:
    assert osa_distance("", "abc") == 3
    assert osa_distance("ab", "ba") == 1
    assert osa_distance("kitten", "sitting") == 3


def test_hint_mask() -> None:
    assert hint_mask("gave", EN) == "g___"
    assert hint_mask("up", EN) == "u_"
    assert hint_mask("포기했어요", KO) == "포____"
    assert hint_mask("안 들어요", KO) == "안 ___"
    assert hint_mask("don't", EN) == "d__'_"
    assert hint_mask("well-known", EN) == "w___-_____"
    assert hint_mask(unicodedata.normalize("NFD", "포기"), KO) == "포_"


def test_segments() -> None:
    text = "Don't give it up now"
    assert gap_segments(text, [(6, 10), (14, 16)]) == [
        Segment("Don't ", None),
        Segment(None, 0),
        Segment(" it ", None),
        Segment(None, 1),
        Segment(" now", None),
    ]
    assert expected_display(text, [(6, 10), (14, 16)]) == ["give", "up"]
    assert gap_segments("Give up now", [(0, 7)]) == [Segment(None, 0), Segment(" now", None)]
    assert gap_segments("Never give up", [(6, 13)]) == [Segment("Never ", None), Segment(None, 0)]
    three = gap_segments("a b c d e", [(0, 1), (4, 5), (8, 9)])
    assert [s.blank for s in three if s.blank is not None] == [0, 1, 2]
