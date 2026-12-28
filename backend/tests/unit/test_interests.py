import pytest

from app.domain.enrichment import EnrichmentErrorCode, EnrichmentInputError
from app.domain.interests import (
    PROMPT_LABELS,
    InterestTopic,
    interests_for_prompt,
    validate_topics,
)


def test_every_topic_has_a_prompt_label() -> None:
    assert set(PROMPT_LABELS) == set(InterestTopic)


def test_topics_are_deduplicated_and_follow_the_list_order() -> None:
    assert validate_topics(["science", "travel", "science"]) == ["travel", "science"]


def test_unknown_topic_is_rejected() -> None:
    with pytest.raises(EnrichmentInputError) as exc:
        validate_topics(["travel", "football"])

    assert exc.value.code == EnrichmentErrorCode.INVALID_INTEREST_TOPIC


@pytest.mark.parametrize(
    ("topics", "text", "expected"),
    [
        (["movies_series", "travel"], None, "travel, movies and TV series"),
        ([], "futebol, cafe", "futebol, cafe"),
        (["music"], "futebol", "music, futebol"),
        ([], None, None),
        (["removed_topic"], None, None),
    ],
)
def test_interests_for_prompt(topics: list[str], text: str | None, expected: str | None) -> None:
    assert interests_for_prompt(topics, text) == expected
