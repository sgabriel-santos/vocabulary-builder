import uuid
from datetime import UTC, datetime, timedelta

from app.application.enrichment.prompt import (
    OccurrenceInput,
    build_prompt,
    prompt_version,
    repair_instruction,
    system_prompt,
)
from app.domain.languages import Language

T0 = datetime(2026, 12, 1, 12, tzinfo=UTC)


def _occurrence(sentence: str | None, minutes: int, text: str = "gave up") -> OccurrenceInput:
    return OccurrenceInput(
        id=uuid.uuid4(),
        original_text=text,
        context_sentence=sentence,
        captured_at=T0 + timedelta(minutes=minutes),
    )


def test_system_prompt_is_loaded_from_versioned_file() -> None:
    assert prompt_version(Language.KO) == "enrich_term.v4.ko"
    assert "occurrence_senses" in system_prompt(Language.EN)
    assert 'Each example sentence has "sense"' in system_prompt(Language.EN)
    assert "{language_name}" not in system_prompt(Language.EN)


def test_system_prompt_has_only_the_section_of_the_language() -> None:
    english, korean = system_prompt(Language.EN), system_prompt(Language.KO)

    assert "## English" in english and "ipa_us" in english
    assert "## Korean" not in english and "romanization" not in english
    assert "## Korean" in korean and "romanization" in korean
    assert "## English" not in korean and "ipa_us" not in korean
    assert "learning Korean" in korean


def test_system_prompt_has_the_portuguese_rules_and_korean_speech_forms() -> None:
    english, korean = system_prompt(Language.EN), system_prompt(Language.KO)

    assert "## Brazilian Portuguese" in english and "## Brazilian Portuguese" in korean
    assert '"speech_forms"' in korean and "conjugations" not in korean
    assert "speech_forms" not in english
    assert "leaves out the subject" in korean


def test_system_prompt_file_is_read_once_per_language() -> None:
    system_prompt.cache_clear()
    system_prompt(Language.KO)
    system_prompt(Language.KO)
    system_prompt(Language.EN)

    assert system_prompt.cache_info().misses == 2


def test_user_message_names_the_language_before_the_term() -> None:
    prompt = build_prompt(
        language=Language.KO, term_text="먹다", occurrences=[], cefr_level="A1", interests=None
    )

    assert prompt.user.startswith("Language: Korean\nTerm: 먹다")


def test_occurrences_with_sentence_are_numbered_in_capture_order() -> None:
    later = _occurrence("She gave up smoking.", 10)
    earlier = _occurrence("Never give up!", 5, text="give up")

    prompt = build_prompt(
        language=Language.EN,
        term_text="give up",
        occurrences=[later, earlier],
        cefr_level="B1",
        interests=None,
    )

    assert '1. (seen as "give up") Never give up!' in prompt.user
    assert '2. (seen as "gave up") She gave up smoking.' in prompt.user
    assert prompt.request.occurrence_numbers == (1, 2)
    assert prompt.occurrence_ids == {1: earlier.id, 2: later.id}


def test_occurrences_without_sentence_are_left_out() -> None:
    bare = _occurrence(None, 1)
    empty = _occurrence("", 2)
    with_sentence = _occurrence("He gave up.", 3)

    prompt = build_prompt(
        language=Language.EN,
        term_text="give up",
        occurrences=[bare, empty, with_sentence],
        cefr_level="B1",
        interests=None,
    )

    assert prompt.request.occurrence_numbers == (1,)
    assert prompt.occurrence_ids == {1: with_sentence.id}


def test_no_context_sentences() -> None:
    prompt = build_prompt(
        language=Language.EN, term_text="give up", occurrences=[], cefr_level="B1", interests=None
    )

    assert "Context sentences: none" in prompt.user
    assert prompt.request.occurrence_numbers == ()
    assert prompt.request.term_text == "give up"


def test_level_and_interests_are_included() -> None:
    prompt = build_prompt(
        language=Language.EN,
        term_text="give up",
        occurrences=[],
        cefr_level="C1",
        interests="software, cycling",
    )

    assert "Learner level (CEFR): C1" in prompt.user
    assert "Learner interests: software, cycling" in prompt.user
    assert prompt.system == system_prompt(Language.EN)


def test_empty_interests_are_omitted() -> None:
    prompt = build_prompt(
        language=Language.EN, term_text="give up", occurrences=[], cefr_level="B1", interests=""
    )

    assert "interests" not in prompt.user


def test_repair_instruction_carries_validation_error() -> None:
    message = repair_instruction("senses: Field required")

    assert "senses: Field required" in message
    assert "complete, corrected JSON" in message
