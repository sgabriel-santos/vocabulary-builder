"""Temas de interesse: lista fixa e o texto que vai para a IA (RN-007, RN-008). Sem I/O."""

from collections.abc import Collection
from enum import StrEnum

from app.domain.enrichment import EnrichmentErrorCode, EnrichmentInputError


class InterestTopic(StrEnum):
    TRAVEL = "travel"
    TECHNOLOGY = "technology"
    WORK = "work"
    STUDIES = "studies"
    MOVIES_SERIES = "movies_series"
    MUSIC = "music"
    BOOKS = "books"
    GAMES = "games"
    SPORTS = "sports"
    COOKING = "cooking"
    HEALTH = "health"
    NATURE = "nature"
    ANIMALS = "animals"
    ART = "art"
    FASHION = "fashion"
    NEWS = "news"
    FAMILY = "family"
    SCIENCE = "science"


PROMPT_LABELS: dict[InterestTopic, str] = {
    InterestTopic.TRAVEL: "travel",
    InterestTopic.TECHNOLOGY: "technology",
    InterestTopic.WORK: "work",
    InterestTopic.STUDIES: "studies",
    InterestTopic.MOVIES_SERIES: "movies and TV series",
    InterestTopic.MUSIC: "music",
    InterestTopic.BOOKS: "books",
    InterestTopic.GAMES: "games",
    InterestTopic.SPORTS: "sports",
    InterestTopic.COOKING: "cooking",
    InterestTopic.HEALTH: "health",
    InterestTopic.NATURE: "nature",
    InterestTopic.ANIMALS: "animals",
    InterestTopic.ART: "art",
    InterestTopic.FASHION: "fashion",
    InterestTopic.NEWS: "news",
    InterestTopic.FAMILY: "family",
    InterestTopic.SCIENCE: "science",
}


def validate_topics(topics: Collection[str]) -> list[str]:
    """Sem repetidos e na ordem da lista fixa."""
    if any(topic not in PROMPT_LABELS for topic in topics):
        raise EnrichmentInputError(EnrichmentErrorCode.INVALID_INTEREST_TOPIC, "interest_topics")
    return [topic.value for topic in InterestTopic if topic in topics]


def interests_for_prompt(topics: Collection[str], text: str | None) -> str | None:
    parts = [PROMPT_LABELS[topic] for topic in InterestTopic if topic in topics]
    if text:
        parts.append(text)
    return ", ".join(parts) or None
