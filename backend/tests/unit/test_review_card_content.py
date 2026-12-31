import inspect
import uuid
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from app.domain.review import (
    AiSentenceSource,
    FrontKind,
    OccurrenceSource,
    SenseContent,
    back_layout,
    find_highlight,
    select_front,
)

T0 = datetime(2026, 11, 1, 12, 0, tzinfo=UTC)
CURLY = "\N{RIGHT SINGLE QUOTATION MARK}"
FORMS = ("give up", "gives up", "gave up", "given up", "giving up")
SENSES = [
    SenseContent("phrasal verb", "to stop doing something", "desistir"),
    SenseContent("phrasal verb", "to stop trying", "render-se"),
    SenseContent("phrasal verb", "to hand over", "entregar"),
]


def occ(
    n: int,
    sentence: str | None,
    *,
    minutes: int = 0,
    sense: int | None = None,
    original: str = "give up",
    translation: str | None = None,
) -> OccurrenceSource:
    return OccurrenceSource(
        id=uuid.UUID(int=n),
        context_sentence=sentence,
        captured_at=T0 + timedelta(minutes=minutes),
        sense_index=sense,
        original_text=original,
        translation=translation,
    )


def ai(
    n: int,
    text: str,
    *,
    position: int,
    sense: int | None = None,
    translation: str = "tradução",
    used_form: str | None = None,
) -> AiSentenceSource:
    return AiSentenceSource(
        id=uuid.UUID(int=n),
        text=text,
        translation_pt=translation,
        sense_index=sense,
        position=position,
        used_form=used_form,
    )


# --- select_front (RN-001) ---


def test_rotation_follows_capture_order_and_wraps() -> None:
    occurrences = [occ(2, "B gave up.", minutes=5), occ(1, "A gave up.", minutes=1)]
    texts = [select_front(c, occurrences, [], FORMS).text for c in range(4)]  # type: ignore[union-attr]
    assert texts == ["A gave up.", "B gave up.", "A gave up.", "B gave up."]


def test_occurrences_without_sentence_are_skipped() -> None:
    occurrences = [occ(1, None), occ(2, "   ", minutes=1), occ(3, "She gave up.", minutes=2)]
    choice = select_front(1, occurrences, [ai(9, "AI gave up.", position=0)], FORMS)
    assert choice is not None
    assert (choice.kind, choice.ref_id, choice.text) == (
        FrontKind.OCCURRENCE,
        uuid.UUID(int=3),
        "She gave up.",
    )
    assert choice.forms == ("give up",)
    assert choice.translation is None


def test_ai_sentences_only_without_occurrence_sentences() -> None:
    sentences = [
        ai(2, "Second gave up.", position=1, sense=1),
        ai(1, "First gave up.", position=0, sense=0, translation="primeira"),
    ]
    first = select_front(0, [occ(5, None)], sentences, FORMS)
    second = select_front(1, [occ(5, None)], sentences, FORMS)
    assert first is not None and second is not None
    assert (first.kind, first.text, first.sense_index) == (
        FrontKind.AI_SENTENCE,
        "First gave up.",
        0,
    )
    assert first.translation == "primeira"
    assert first.forms == FORMS
    assert second.text == "Second gave up."


def test_no_sentence_means_term_only() -> None:
    assert select_front(3, [occ(1, None)], [], FORMS) is None


def test_user_sentences_never_take_part() -> None:
    # A interface não aceita frases próprias: só ocorrências e frases da IA chegam aqui.
    params = tuple(inspect.signature(select_front).parameters)
    assert params == ("cursor", "occurrences", "ai_sentences", "ai_forms")


# --- find_highlight (RN-001) ---


def test_case_insensitive_match_returns_original_indices() -> None:
    sentence = "Never GIVE UP on your dreams."
    start, end = find_highlight(sentence, ["give up"])  # type: ignore[misc]
    assert sentence[start:end] == "GIVE UP"


def test_word_boundary() -> None:
    assert find_highlight("Grab a cup of tea.", ["up"]) is None
    assert find_highlight("Look up, please.", ["up"]) == (5, 7)


def test_curly_quotes_in_sentence_and_form() -> None:
    sentence = f"I don{CURLY}t know."
    assert find_highlight(sentence, ["don't"]) == (2, 7)
    assert find_highlight("I don't know.", [f"don{CURLY}t"]) == (2, 7)


def test_inflected_form() -> None:
    sentence = "She gave up smoking."
    assert find_highlight(sentence, FORMS) == (4, 11)


def test_longer_form_preferred() -> None:
    sentence = "He gave up in the end."
    assert find_highlight(sentence, ["gave", "gave up"]) == (3, 10)


def test_separated_phrasal_verb_is_not_highlighted() -> None:
    assert find_highlight("She gave it up last year.", FORMS) is None


def test_regex_characters_in_form_are_literal() -> None:
    assert find_highlight("Use e.g. this one.", ["e.g."]) == (4, 8)
    assert find_highlight("Use eggs.", ["e.g."]) is None


@pytest.mark.parametrize("forms", [[], ["", "  "]])
def test_no_forms(forms: list[str]) -> None:
    assert find_highlight("Anything.", forms) is None


def test_used_form_marks_the_form_even_attached_to_a_particle() -> None:
    sentence = ai(1, "저는 학교에 가요.", position=0, used_form="학교에")
    choice = select_front(0, [], [sentence], ["학교"])
    assert choice is not None
    assert choice.forms == ("학교에",) and choice.exact
    assert find_highlight(choice.text, choice.forms, exact=choice.exact) == (3, 6)


def test_partial_used_form_is_highlighted_when_exact() -> None:
    assert find_highlight("저는 학교에 가요.", ["학교"]) is None
    assert find_highlight("저는 학교에 가요.", ["학교"], exact=True) == (3, 5)
    assert find_highlight("She is running.", ["run"], exact=True) == (7, 10)


def test_without_used_form_front_uses_ai_forms() -> None:
    choice = select_front(0, [], [ai(1, "She gave up.", position=0)], FORMS)
    assert choice is not None
    assert choice.forms == FORMS and not choice.exact


# --- back_layout (RN-002) ---


def test_highlighted_sense_first_then_payload_order() -> None:
    choice = select_front(0, [occ(1, "He gave up the keys.", sense=2)], [], FORMS)
    layout = back_layout(SENSES, choice, [])
    assert layout.highlighted_sense == 2
    assert [s.index for s in layout.senses] == [2, 0, 1]
    assert layout.senses[0].content == SENSES[2]
    assert not layout.reprocess_hint
    assert layout.sentence_translation is None


def test_sense_out_of_range_means_no_highlight() -> None:
    choice = select_front(0, [occ(1, "He gave up.", sense=7)], [], FORMS)
    layout = back_layout(SENSES, choice, [])
    assert layout.highlighted_sense is None
    assert [s.index for s in layout.senses] == [0, 1, 2]


def test_term_only_front_shows_all_senses_without_highlight() -> None:
    layout = back_layout(SENSES, None, [])
    assert layout.highlighted_sense is None
    assert [s.index for s in layout.senses] == [0, 1, 2]
    assert not layout.reprocess_hint


def test_example_per_sense_excludes_the_front_sentence() -> None:
    sentences = [
        ai(1, "S0 first.", position=0, sense=0),
        ai(2, "S0 second.", position=1, sense=0),
        ai(3, "S1 only.", position=2, sense=1),
        ai(4, "No sense.", position=3),
    ]
    choice = select_front(0, [], sentences, FORMS)  # frente = S0 first
    layout = back_layout(SENSES, choice, sentences)
    examples = {s.index: s.example.text if s.example else None for s in layout.senses}
    assert examples == {0: "S0 second.", 1: "S1 only.", 2: None}
    assert layout.sentence_translation == "tradução"


def test_ai_sentence_without_sense_shows_reprocess_hint() -> None:
    sentences = [ai(1, "Old gave up.", position=0)]
    layout = back_layout(SENSES, select_front(0, [], sentences, FORMS), sentences)
    assert layout.reprocess_hint
    assert layout.highlighted_sense is None
    assert layout.sentence_translation == "tradução"


def test_occurrence_without_sense_has_no_hint() -> None:
    layout = back_layout(SENSES, select_front(0, [occ(1, "He gave up.")], [], FORMS), [])
    assert not layout.reprocess_hint
    assert layout.highlighted_sense is None


def test_occurrence_translation_goes_to_the_back() -> None:
    choice = select_front(0, [occ(1, "He gave up.", translation="Ele desistiu.")], [], FORMS)
    assert choice is not None
    assert choice.translation == "Ele desistiu."
    layout = back_layout(SENSES, choice, [])
    assert layout.sentence_translation == "Ele desistiu."
    assert not layout.reprocess_hint


def test_layout_without_front_has_no_translation() -> None:
    """Lacuna: o verso é montado sem frente."""
    assert back_layout(SENSES, None, [], highlight_sense=0).sentence_translation is None


# --- select_front: sentido pretendido (F-24, RN-005) ---


def intent(n: int, sense: int | None, *, sentence: str | None = None) -> OccurrenceSource:
    return replace(occ(n, sentence, sense=sense), has_intent=True)


SENSES_AI = [
    ai(10, "A0", position=0, sense=0),
    ai(11, "B1", position=1, sense=1),
    ai(12, "C2", position=2, sense=2),
    ai(13, "D1", position=3, sense=1),
]


def _rotation(occurrences: list[OccurrenceSource]) -> list[str]:
    choices = [select_front(c, occurrences, SENSES_AI, []) for c in range(4)]
    return [choice.text for choice in choices if choice is not None]


def test_only_sentences_of_the_intended_sense_rotate() -> None:
    assert _rotation([intent(1, 1)]) == ["B1", "D1", "B1", "D1"]


def test_two_intended_senses_rotate_together() -> None:
    assert _rotation([intent(1, 1), intent(2, 2)]) == ["B1", "C2", "D1", "B1"]


@pytest.mark.parametrize(
    "occurrences",
    [[intent(1, None)], [intent(1, 5)], [occ(1, None, sense=1)]],
    ids=["no-association", "no-sentence-of-sense", "sense-without-intent"],
)
def test_full_rotation_without_a_usable_intent(occurrences: list[OccurrenceSource]) -> None:
    assert _rotation(occurrences) == ["A0", "B1", "C2", "D1"]


def test_user_sentence_wins_over_the_intended_sense() -> None:
    occurrences = [intent(1, 1), occ(2, "I gave up.", sense=0)]

    assert _rotation(occurrences) == ["I gave up."] * 4
