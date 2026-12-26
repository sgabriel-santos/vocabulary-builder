import uuid
from datetime import UTC, datetime

from app.application.exercises.prompt import (
    PreviousGap,
    PromptKind,
    build_distractors_prompt,
    build_gap_prompt,
    prompt_version,
    repair_instruction,
    system_prompt,
    target_sense_index,
)
from app.domain.languages import Language
from app.domain.review import AiSentenceSource, OccurrenceSource, SenseContent

SENSES = [
    SenseContent("phrasal verb", "to stop trying", "desistir"),
    SenseContent("phrasal verb", "to stop a habit", "largar, parar de"),
]
AT = datetime(2025, 12, 1, tzinfo=UTC)


def _gap(previous: list[PreviousGap], avoid: list[str] | None = None, sense_index: int = 0):  # type: ignore[no-untyped-def]
    return build_gap_prompt(
        language=Language.EN,
        term_text="give up",
        term_type="phrasal_verb",
        canonical_form="give up",
        senses=SENSES,
        sense_index=sense_index,
        cefr_level="B1",
        interests="football",
        avoid_sentences=avoid or ["He never gives up."],
        previous=previous,
    )


def test_distractors_prompt_lists_all_senses_and_translations() -> None:
    prompt = build_distractors_prompt(
        language=Language.EN, term_text="give up", term_type="phrasal_verb", senses=SENSES
    )

    assert "Term: give up (phrasal_verb)" in prompt.user
    assert "1. (phrasal verb) to stop trying — desistir" in prompt.user
    assert "2. (phrasal verb) to stop a habit — largar, parar de" in prompt.user
    assert "Correct option: desistir (8 characters)" in prompt.user
    assert prompt.translations == ("desistir", "largar, parar de")
    assert prompt.term_text == "give up"


def test_gap_prompt_has_level_interests_target_sense_and_avoid_list() -> None:
    prompt = _gap([PreviousGap("Don't give it up now.", ["give", "up"])], sense_index=1)

    assert "Learner level (CEFR): B1" in prompt.user
    assert "Learner interests: football" in prompt.user
    assert "Target sense: (phrasal verb) to stop a habit — largar, parar de" in prompt.user
    assert "Other senses:\n1. (phrasal verb) to stop trying — desistir" in prompt.user
    assert "- He never gives up." in prompt.user
    assert "- Don't give it up now. [parts: give | up]" in prompt.user
    assert prompt.sense_index == 1
    assert prompt.existing_sentences == ("He never gives up.", "Don't give it up now.")


def test_gap_prompt_keeps_only_the_last_five_previous_sentences() -> None:
    previous = [PreviousGap(f"Sentence {i}.", ["x"]) for i in range(7)]

    prompt = _gap(previous)

    assert "Sentence 0." not in prompt.user
    assert "Sentence 1." not in prompt.user
    assert "- Sentence 2. [parts: x]" in prompt.user
    assert "- Sentence 6. [parts: x]" in prompt.user
    assert len(prompt.existing_sentences) == 1 + 7


def test_target_sense_is_the_one_of_the_next_front() -> None:
    occurrences = [
        OccurrenceSource(uuid.uuid4(), "He gave up.", AT, 1, "gave up"),
        OccurrenceSource(uuid.uuid4(), "I give up!", AT.replace(day=2), 0, "give up"),
    ]

    assert target_sense_index(0, occurrences, [], ["give up"], 2) == 1
    assert target_sense_index(1, occurrences, [], ["give up"], 2) == 0
    assert target_sense_index(2, occurrences, [], ["give up"], 2) == 1


def test_target_sense_defaults_to_zero() -> None:
    no_sense = [OccurrenceSource(uuid.uuid4(), "He gave up.", AT, None, "gave up")]
    out_of_range = [AiSentenceSource(uuid.uuid4(), "I give up.", None, 5, 0)]

    assert target_sense_index(0, [], [], ["give up"], 2) == 0
    assert target_sense_index(0, no_sense, [], ["give up"], 2) == 0
    assert target_sense_index(0, [], out_of_range, ["give up"], 2) == 0


def test_language_section_and_version_follow_the_language() -> None:
    ko = system_prompt(PromptKind.GAP_SENTENCE, Language.KO)
    en = system_prompt(PromptKind.GAP_SENTENCE, Language.EN)
    distractors_ko = system_prompt(PromptKind.DISTRACTORS, Language.KO)

    assert "## Korean specifics" in ko and "## English specifics" not in ko
    assert "## English specifics" in en and "Korean" not in en.split("## English")[1]
    assert "never in Korean and never romanized" in distractors_ko
    assert "{language_name}" not in ko + en + distractors_ko
    assert prompt_version(PromptKind.DISTRACTORS, Language.EN) == "distractors.v2.en"
    assert prompt_version(PromptKind.GAP_SENTENCE, Language.KO) == "gap_sentence.v1.ko"


def test_repair_instruction_carries_the_error() -> None:
    assert "parts[1] not found" in repair_instruction("parts[1] not found")
