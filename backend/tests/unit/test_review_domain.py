import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest

from app.domain.review import (
    CardState,
    FrontChoice,
    FrontKind,
    Mastery,
    Phase,
    Rating,
    ReviewErrorCode,
    ReviewInputError,
    ReviewSettings,
    SchedulingState,
    SenseContent,
    apply_grade,
    back_layout,
    business_date,
    mastery,
    strength,
    validate_review_settings,
)

NOW = datetime(2026, 12, 6, 15, 0, tzinfo=UTC)


def _scheduling(phase: Phase = Phase.REVIEW, stability: float | None = 10.0) -> SchedulingState:
    return SchedulingState(
        phase=phase,
        step=None if phase == Phase.REVIEW else 0,
        stability=stability,
        difficulty=5.0 if stability is not None else None,
        due_at=NOW + timedelta(days=3),
        last_review_at=NOW - timedelta(days=2),
    )


def _card(phase: Phase, reps: int = 3, lapses: int = 1, cursor: int = 2) -> CardState:
    return CardState(_scheduling(phase), reps=reps, lapses=lapses, front_cursor=cursor)


# --- apply_grade (RN-012) ---


def test_again_in_review_counts_a_lapse() -> None:
    after = apply_grade(_card(Phase.REVIEW), Rating.AGAIN, _scheduling(Phase.RELEARNING))
    assert after.lapses == 2


@pytest.mark.parametrize("phase", [Phase.LEARNING, Phase.RELEARNING])
def test_again_while_stepping_does_not_count_a_lapse(phase: Phase) -> None:
    after = apply_grade(_card(phase), Rating.AGAIN, _scheduling(phase))
    assert after.lapses == 1


@pytest.mark.parametrize("rating", [Rating.HARD, Rating.GOOD, Rating.EASY])
def test_other_ratings_in_review_do_not_count_a_lapse(rating: Rating) -> None:
    assert apply_grade(_card(Phase.REVIEW), rating, _scheduling()).lapses == 1


def test_grade_advances_reps_and_front_cursor_and_takes_the_scheduler_state() -> None:
    scheduled = _scheduling(Phase.REVIEW, stability=20.0)
    after = apply_grade(_card(Phase.REVIEW), Rating.GOOD, scheduled)
    assert (after.reps, after.front_cursor) == (4, 3)
    assert after.scheduling == scheduled


def test_new_card_is_reps_zero() -> None:
    assert _card(Phase.LEARNING, reps=0).is_new
    assert not _card(Phase.LEARNING, reps=1).is_new


# --- snapshot (§2.2 do blueprint) ---


def test_snapshot_round_trip_in_utc() -> None:
    card = _card(Phase.REVIEW)
    snapshot = card.to_snapshot()
    assert snapshot == {
        "phase": "review",
        "step": None,
        "stability": 10.0,
        "difficulty": 5.0,
        "due_at": "2026-12-09T15:00:00+00:00",
        "last_review_at": "2026-12-04T15:00:00+00:00",
        "reps": 3,
        "lapses": 1,
        "front_cursor": 2,
    }
    assert CardState.from_snapshot(snapshot) == card


def test_snapshot_of_new_card_and_offset_normalized_to_utc() -> None:
    local = datetime.fromisoformat("2026-12-06T09:00:00-03:00")
    card = CardState(
        SchedulingState(Phase.LEARNING, 0, None, None, local, None),
        reps=0,
        lapses=0,
        front_cursor=0,
    )
    snapshot = card.to_snapshot()
    assert snapshot["due_at"] == "2026-12-06T12:00:00+00:00"
    assert snapshot["last_review_at"] is None
    restored = CardState.from_snapshot(snapshot)
    assert restored.scheduling.due_at.tzinfo == UTC
    assert restored == card


def test_snapshot_rejects_naive_datetime() -> None:
    card = CardState(
        SchedulingState(Phase.LEARNING, 0, None, None, datetime(2026, 12, 6), None),
        reps=0,
        lapses=0,
        front_cursor=0,
    )
    with pytest.raises(ValueError, match="timezone-aware"):
        card.to_snapshot()


# --- mastery (RN-013) ---

L, P = 60, 5


@pytest.mark.parametrize(
    ("reps", "phase", "stability", "lapses", "expected"),
    [
        (0, Phase.LEARNING, None, 0, Mastery.NEW),
        (0, Phase.LEARNING, None, 9, Mastery.NEW),  # nunca recebeu nota vence tudo
        (5, Phase.REVIEW, 60.0, 0, Mastery.MASTERED),
        (5, Phase.REVIEW, 59.99, 0, Mastery.REVIEW),
        (5, Phase.LEARNING, 70.0, 0, Mastery.MASTERED),
        (5, Phase.RELEARNING, 70.0, 0, Mastery.LEARNING),  # reaprendendo não é dominado
        (9, Phase.REVIEW, 70.0, 6, Mastery.MASTERED),  # dominado antes de problemático
        (9, Phase.REVIEW, 10.0, 5, Mastery.LEECH),
        (9, Phase.REVIEW, 10.0, 4, Mastery.REVIEW),
        (9, Phase.RELEARNING, 70.0, 5, Mastery.LEECH),  # problemático antes de aprendendo
        (9, Phase.RELEARNING, 2.0, 5, Mastery.LEECH),
        (2, Phase.LEARNING, 1.0, 0, Mastery.LEARNING),
        (4, Phase.RELEARNING, 3.0, 1, Mastery.LEARNING),
        (4, Phase.REVIEW, 3.0, 1, Mastery.REVIEW),
    ],
)
def test_mastery_rules_in_order(
    reps: int, phase: Phase, stability: float | None, lapses: int, expected: Mastery
) -> None:
    result = mastery(
        reps=reps,
        phase=phase,
        stability=stability,
        lapses=lapses,
        mastered_days=L,
        leech_lapses=P,
    )
    assert result == expected


def test_leech_becomes_mastered_with_high_stability_and_leech_again_after_new_lapse() -> None:
    def classify(phase: Phase, stability: float) -> Mastery:
        return mastery(
            reps=20, phase=phase, stability=stability, lapses=6, mastered_days=L, leech_lapses=P
        )

    assert classify(Phase.REVIEW, 30.0) == Mastery.LEECH
    assert classify(Phase.REVIEW, 61.0) == Mastery.MASTERED
    assert classify(Phase.RELEARNING, 8.0) == Mastery.LEECH


def test_changing_threshold_reclassifies() -> None:
    kwargs = {"reps": 5, "phase": Phase.REVIEW, "stability": 40.0, "lapses": 0, "leech_lapses": P}
    assert mastery(**kwargs, mastered_days=60) == Mastery.REVIEW  # type: ignore[arg-type]
    assert mastery(**kwargs, mastered_days=30) == Mastery.MASTERED  # type: ignore[arg-type]


# --- strength (RN-014) ---


@pytest.mark.parametrize(
    ("stability", "expected"),
    [
        (0.0, 1),
        (0.99, 1),
        (1.0, 2),
        (6.99, 2),
        (7.0, 3),
        (20.99, 3),
        (21.0, 4),
        (59.99, 4),
        (60.0, 5),
        (400.0, 5),
    ],
)
def test_strength_boundaries_with_threshold_60(stability: float, expected: int) -> None:
    assert strength(reps=3, stability=stability, mastered_days=60) == expected


@pytest.mark.parametrize(
    ("stability", "expected"),
    [(0.49, 1), (0.5, 2), (3.49, 2), (3.5, 3), (10.49, 3), (10.5, 4), (29.99, 4), (30.0, 5)],
)
def test_strength_boundaries_scale_with_threshold_30(stability: float, expected: int) -> None:
    assert strength(reps=3, stability=stability, mastered_days=30) == expected


def test_new_card_has_zero_strength() -> None:
    assert strength(reps=0, stability=None, mastered_days=60) == 0


# --- configurações (§2.7 do blueprint) ---

VALID = {
    "desired_retention": Decimal("0.90"),
    "mastered_stability_days": 60,
    "leech_lapses": 5,
}


def _validate(**overrides: object) -> ReviewSettings:
    return validate_review_settings(**{**VALID, **overrides})  # type: ignore[arg-type]


def test_defaults_are_valid() -> None:
    assert _validate() == ReviewSettings()


@pytest.mark.parametrize("value", ["0.80", "0.97", "0.9", "0.85"])
def test_retention_accepted(value: str) -> None:
    assert _validate(desired_retention=Decimal(value)).desired_retention == Decimal(value)


@pytest.mark.parametrize("value", ["0.79", "0.98", "0.925", "NaN", "Infinity"])
def test_retention_rejected(value: str) -> None:
    with pytest.raises(ReviewInputError) as exc:
        _validate(desired_retention=Decimal(value))
    assert exc.value.code == ReviewErrorCode.INVALID_RETENTION
    assert exc.value.field == "desired_retention"


@pytest.mark.parametrize(
    ("field", "code", "accepted", "rejected"),
    [
        (
            "mastered_stability_days",
            ReviewErrorCode.INVALID_MASTERED_THRESHOLD,
            (14, 365),
            (13, 366),
        ),
        ("leech_lapses", ReviewErrorCode.INVALID_LEECH_THRESHOLD, (2, 20), (1, 21)),
    ],
)
def test_integer_ranges(
    field: str, code: ReviewErrorCode, accepted: tuple[int, int], rejected: tuple[int, int]
) -> None:
    for value in accepted:
        assert getattr(_validate(**{field: value}), field) == value
    for value in rejected:
        with pytest.raises(ReviewInputError) as exc:
            _validate(**{field: value})
        assert (exc.value.code, exc.value.field) == (code, field)


# --- business_date (RN-010) ---


def test_business_date_turns_at_midnight_in_brasilia() -> None:
    assert business_date(datetime(2026, 12, 7, 2, 59, tzinfo=UTC)) == date(2026, 12, 6)
    assert business_date(datetime(2026, 12, 7, 3, 0, tzinfo=UTC)) == date(2026, 12, 7)


def test_business_date_requires_aware_datetime() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        business_date(datetime(2026, 12, 7))


def _senses() -> list[SenseContent]:
    return [SenseContent("n", f"d{i}", f"t{i}") for i in range(3)]


def _choice(sense_index: int | None) -> FrontChoice:
    return FrontChoice(FrontKind.OCCURRENCE, uuid.uuid4(), "x", sense_index, None, ())


def test_back_layout_highlight_sense_takes_precedence_over_choice() -> None:
    layout = back_layout(_senses(), _choice(1), [], highlight_sense=2)
    assert layout.highlighted_sense == 2
    assert next(s.index for s in layout.senses) == 2


def test_back_layout_out_of_range_highlight_sense_has_no_highlight() -> None:
    layout = back_layout(_senses(), _choice(1), [], highlight_sense=7)
    assert layout.highlighted_sense is None
    assert [s.index for s in layout.senses] == [0, 1, 2]
