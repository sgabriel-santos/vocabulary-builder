import pytest

from app.domain.enrichment import CefrLevel, EnrichmentErrorCode, EnrichmentInputError
from app.domain.languages import (
    DEFAULT_LANGUAGE,
    DEFAULT_LANGUAGE_CEFR,
    LANGUAGES,
    Language,
    LanguageErrorCode,
    LanguageInputError,
    LanguageSettings,
    displayed_definition,
    parse_language,
    validate_language_settings,
)
from app.domain.review import ReviewErrorCode, ReviewInputError

BOTH = {"definition": "target", "definition_pt": "pt"}


@pytest.mark.parametrize("level", [CefrLevel.A1, CefrLevel.A2])
def test_low_levels_prefer_pt(level: CefrLevel) -> None:
    assert displayed_definition(BOTH, level) == "pt"


@pytest.mark.parametrize("level", [CefrLevel.B1, CefrLevel.B2, CefrLevel.C1, CefrLevel.C2])
def test_high_levels_prefer_target(level: CefrLevel) -> None:
    assert displayed_definition(BOTH, level) == "target"


def test_missing_pt_falls_back_to_target() -> None:
    assert displayed_definition({"definition": "target"}, CefrLevel.A1) == "target"
    null_pt = {"definition": "target", "definition_pt": None}
    assert displayed_definition(null_pt, CefrLevel.A1) == "target"


def test_missing_target_falls_back_to_pt() -> None:
    assert displayed_definition({"definition_pt": "pt"}, CefrLevel.C1) == "pt"


def test_no_definition_gives_empty_string() -> None:
    assert displayed_definition({}, CefrLevel.B1) == ""


def test_default_settings() -> None:
    assert DEFAULT_LANGUAGE is Language.EN
    assert LanguageSettings() == LanguageSettings(DEFAULT_LANGUAGE_CEFR, 10, 100)
    validated = validate_language_settings(
        cefr_level="A1", new_cards_per_day=10, reviews_per_day=100
    )
    assert validated == LanguageSettings()


def test_invalid_cefr() -> None:
    with pytest.raises(EnrichmentInputError) as e:
        validate_language_settings(cefr_level="D1", new_cards_per_day=10, reviews_per_day=100)
    assert e.value.code == EnrichmentErrorCode.INVALID_CEFR


@pytest.mark.parametrize(
    ("new", "reviews", "code"),
    [
        (-1, 100, ReviewErrorCode.INVALID_NEW_PER_DAY),
        (51, 100, ReviewErrorCode.INVALID_NEW_PER_DAY),
        (10, 9, ReviewErrorCode.INVALID_REVIEWS_PER_DAY),
        (10, 501, ReviewErrorCode.INVALID_REVIEWS_PER_DAY),
    ],
)
def test_limits_out_of_range(new: int, reviews: int, code: ReviewErrorCode) -> None:
    with pytest.raises(ReviewInputError) as e:
        validate_language_settings(cefr_level="B1", new_cards_per_day=new, reviews_per_day=reviews)
    assert e.value.code == code


def test_parse_language() -> None:
    assert parse_language("ko") is Language.KO
    with pytest.raises(LanguageInputError) as e:
        parse_language("xx")
    assert e.value.code == LanguageErrorCode.INVALID_LANGUAGE


def test_registry_covers_every_language() -> None:
    assert set(LANGUAGES) == set(Language)
    assert LANGUAGES[Language.EN].pronunciation_field == "ipa_us"
    assert LANGUAGES[Language.KO].pronunciation_field == "romanization"
    assert LANGUAGES[Language.KO].name_pt == "Coreano"
