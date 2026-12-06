from datetime import UTC, datetime, timedelta, timezone

import fsrs
import pytest

from app.adapters.scheduling.fsrs_scheduler import (
    LEARNING_STEPS,
    RELEARNING_STEPS,
    FsrsScheduler,
    fuzz_range,
)
from app.domain.review import Phase, Rating, SchedulingState

NOW = datetime(2026, 12, 6, 15, 0, tzinfo=UTC)
SCHEDULER = FsrsScheduler()
NEW = SchedulingState(Phase.LEARNING, 0, None, None, NOW, None)
IN_REVIEW = SchedulingState(Phase.REVIEW, None, 20.0, 5.0, NOW, NOW - timedelta(days=20))


def review(
    state: SchedulingState,
    rating: Rating,
    now: datetime = NOW,
    *,
    retention: float = 0.9,
    seed: str = "card:0",
) -> SchedulingState:
    return SCHEDULER.review(state, rating, now, desired_retention=retention, seed=seed)


def unfuzzed_days(state: SchedulingState, rating: Rating) -> int:
    lib = fsrs.Scheduler(
        learning_steps=LEARNING_STEPS, relearning_steps=RELEARNING_STEPS, enable_fuzzing=False
    )
    card = fsrs.Card(
        card_id=0,
        state=fsrs.State.Review,
        step=None,
        stability=state.stability,
        difficulty=state.difficulty,
        due=state.due_at,
        last_review=state.last_review_at,
    )
    result, _ = lib.review_card(card, fsrs.Rating[rating.name.title()], NOW)
    return (result.due - NOW).days


# --- cartão novo e aprendizado ---


@pytest.mark.parametrize(
    ("rating", "step", "delay"),
    [
        (Rating.AGAIN, 0, timedelta(minutes=1)),
        (Rating.HARD, 0, timedelta(minutes=5, seconds=30)),
        (Rating.GOOD, 1, timedelta(minutes=10)),
    ],
)
def test_new_card_goes_through_learning_steps(rating: Rating, step: int, delay: timedelta) -> None:
    result = review(NEW, rating)
    assert (result.phase, result.step, result.due_at - NOW) == (Phase.LEARNING, step, delay)
    assert result.last_review_at == NOW
    assert result.stability is not None and result.difficulty is not None


def test_new_card_easy_goes_to_review_in_days() -> None:
    result = review(NEW, Rating.EASY)
    assert result.phase == Phase.REVIEW
    assert result.step is None
    assert (result.due_at - NOW) >= timedelta(days=1)
    assert (result.due_at - NOW) % timedelta(days=1) == timedelta(0)


def test_good_on_last_learning_step_graduates_to_review() -> None:
    first = review(NEW, Rating.GOOD)
    later = NOW + timedelta(minutes=10)
    result = review(first, Rating.GOOD, later)
    assert result.phase == Phase.REVIEW
    assert (result.due_at - later).days >= 1


def test_again_in_learning_goes_back_to_first_step() -> None:
    first = review(NEW, Rating.GOOD)
    result = review(first, Rating.AGAIN, NOW + timedelta(minutes=10))
    assert (result.phase, result.step) == (Phase.LEARNING, 0)


# --- revisão e reaprendizado ---


def test_again_in_review_goes_to_relearning_with_lower_stability() -> None:
    result = review(IN_REVIEW, Rating.AGAIN)
    assert (result.phase, result.step, result.due_at - NOW) == (
        Phase.RELEARNING,
        0,
        timedelta(minutes=10),
    )
    assert result.stability is not None and result.stability < 20.0


def test_hard_good_easy_grow_in_review() -> None:
    graded = (Rating.HARD, Rating.GOOD, Rating.EASY)
    hard, good, easy = (review(IN_REVIEW, r).due_at for r in graded)
    assert NOW < hard < good < easy
    assert all(review(IN_REVIEW, r).phase == Phase.REVIEW for r in (Rating.HARD, Rating.GOOD))


def test_good_in_relearning_returns_to_review() -> None:
    relearning = review(IN_REVIEW, Rating.AGAIN)
    later = NOW + timedelta(minutes=10)
    result = review(relearning, Rating.GOOD, later)
    assert result.phase == Phase.REVIEW
    assert result.step is None


def test_higher_retention_gives_shorter_intervals() -> None:
    at_90 = review(IN_REVIEW, Rating.GOOD, retention=0.90).due_at
    at_95 = review(IN_REVIEW, Rating.GOOD, retention=0.95).due_at
    assert at_95 < at_90


# --- fuzz determinístico ---


def test_same_seed_same_result() -> None:
    results = {review(IN_REVIEW, Rating.GOOD, seed="abc:4").due_at for _ in range(5)}
    assert len(results) == 1


def test_fuzz_varies_by_seed_within_the_range() -> None:
    base = unfuzzed_days(IN_REVIEW, Rating.GOOD)
    low, high = fuzz_range(base)
    days = {(review(IN_REVIEW, Rating.GOOD, seed=f"card:{i}").due_at - NOW).days for i in range(60)}
    assert len(days) > 1
    assert all(low <= d <= high for d in days)
    assert all(
        review(IN_REVIEW, Rating.GOOD, seed=f"card:{i}").due_at.time() == NOW.time()
        for i in range(5)
    )


@pytest.mark.parametrize(
    ("days", "expected"),
    [(3, (2, 4)), (10, (8, 12)), (50, (46, 54)), (36500, (34673, 36500))],
)
def test_fuzz_range_matches_hand_computed_values(days: int, expected: tuple[int, int]) -> None:
    # 3: delta = 1 + 0.15 x 0.5; 10: + 0.15 x 4.5 + 0.1 x 3; 50: + 0.1 x 13 + 0.05 x 30.
    assert fuzz_range(days) == expected


def test_intervals_below_three_days_are_not_fuzzed() -> None:
    # Good no último passo de um cartão novo dá 2 dias.
    first = review(NEW, Rating.GOOD)
    later = NOW + timedelta(minutes=10)
    days = {(review(first, Rating.GOOD, later, seed=str(i)).due_at - later) for i in range(20)}
    assert days == {timedelta(days=2)}


def test_now_must_be_utc() -> None:
    with pytest.raises(ValueError, match="UTC"):
        review(NEW, Rating.GOOD, NOW.astimezone(timezone(timedelta(hours=-3))))
    with pytest.raises(ValueError, match="UTC"):
        review(NEW, Rating.GOOD, NOW.replace(tzinfo=None))
