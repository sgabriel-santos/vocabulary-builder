import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from app.domain.audio import (
    AudioStatus,
    AudioUiStatus,
    month_start_utc,
    normalize_audio_text,
    storage_key,
    text_hash,
    tts_cost,
    ui_status,
)

FREE = 900_000
PRICE = Decimal("30")


class TestNormalizeAudioText:
    def test_strips_only_the_ends(self) -> None:
        assert normalize_audio_text("  \n I gave  UP, finally!\t ") == "I gave  UP, finally!"

    @pytest.mark.parametrize("text", ["", "   ", "\n\t "])
    def test_empty_has_no_audio(self, text: str) -> None:
        assert normalize_audio_text(text) is None


class TestTextHash:
    def test_is_stable_sha256(self) -> None:
        assert text_hash("give up") == text_hash("give up")
        assert len(text_hash("give up")) == 32

    def test_case_matters(self) -> None:
        assert text_hash("Give up") != text_hash("give up")


def test_storage_key() -> None:
    user_id = uuid.UUID("00000000-0000-7000-8000-000000000001")
    clip_id = uuid.UUID("00000000-0000-7000-8000-000000000002")
    assert storage_key(user_id, clip_id) == f"{user_id}/{clip_id}.mp3"


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (None, AudioUiStatus.GENERATING),
        (AudioStatus.PENDING, AudioUiStatus.GENERATING),
        (AudioStatus.GENERATING, AudioUiStatus.GENERATING),
        (AudioStatus.READY, AudioUiStatus.READY),
        (AudioStatus.FAILED, AudioUiStatus.FAILED),
    ],
)
def test_ui_status(status: AudioStatus | None, expected: AudioUiStatus) -> None:
    assert ui_status(status) == expected


class TestMonthStartUtc:
    def test_before_midnight_in_brasilia_is_still_previous_month(self) -> None:
        now = datetime(2026, 12, 1, 2, 59, tzinfo=UTC)
        assert month_start_utc(now) == datetime(2026, 11, 1, 3, 0, tzinfo=UTC)

    def test_midnight_in_brasilia_starts_the_month(self) -> None:
        now = datetime(2026, 12, 1, 3, 0, tzinfo=UTC)
        assert month_start_utc(now) == datetime(2026, 12, 1, 3, 0, tzinfo=UTC)

    def test_middle_of_month(self) -> None:
        now = datetime(2026, 12, 17, 15, 30, tzinfo=UTC)
        assert month_start_utc(now) == datetime(2026, 12, 1, 3, 0, tzinfo=UTC)

    def test_naive_datetime_is_rejected(self) -> None:
        with pytest.raises(ValueError, match="timezone-aware"):
            month_start_utc(datetime(2026, 12, 1, 12, 0))


class TestTtsCost:
    def test_within_free_tier_is_zero(self) -> None:
        assert tts_cost(50, 0, FREE, PRICE) == Decimal("0")

    def test_ending_exactly_at_free_tier_is_zero(self) -> None:
        assert tts_cost(50, FREE - 50, FREE, PRICE) == Decimal("0")

    def test_crossing_free_tier_charges_only_the_excess(self) -> None:
        assert tts_cost(50, 899_980, FREE, PRICE) == Decimal("0.0009")

    def test_above_free_tier_charges_everything(self) -> None:
        assert tts_cost(50, 950_000, FREE, PRICE) == Decimal("0.0015")

    def test_no_free_tier(self) -> None:
        assert tts_cost(1_000, 0, 0, PRICE) == Decimal("0.03")

    def test_quantized_to_eight_places(self) -> None:
        cost = tts_cost(1, FREE, FREE, Decimal("0.001"))
        assert cost == Decimal("0E-8")
        assert cost.as_tuple().exponent == -8
        assert tts_cost(1, FREE, FREE, PRICE) == Decimal("0.00003000")
