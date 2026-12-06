"""Agendamento com a lib `fsrs` (implementação oficial do FSRS)."""

import math
import random
from datetime import datetime, timedelta

import fsrs
from fsrs.scheduler import FUZZ_RANGES

from app.domain.review import Phase, Rating, SchedulingState

LEARNING_STEPS = (timedelta(minutes=1), timedelta(minutes=10))
RELEARNING_STEPS = (timedelta(minutes=10),)
MAXIMUM_INTERVAL_DAYS = 36500
FUZZ_MIN_DAYS = 3

_TO_STATE = {
    Phase.LEARNING: fsrs.State.Learning,
    Phase.REVIEW: fsrs.State.Review,
    Phase.RELEARNING: fsrs.State.Relearning,
}
_FROM_STATE = {state: phase for phase, state in _TO_STATE.items()}
_TO_RATING = {
    Rating.AGAIN: fsrs.Rating.Again,
    Rating.HARD: fsrs.Rating.Hard,
    Rating.GOOD: fsrs.Rating.Good,
    Rating.EASY: fsrs.Rating.Easy,
}


def fuzz_range(interval_days: int) -> tuple[int, int]:
    """Mesma faixa de `fsrs.Scheduler._get_fuzzed_interval` (fsrs 6.3)."""
    delta = 1.0
    for r in FUZZ_RANGES:
        delta += r["factor"] * max(min(float(interval_days), r["end"]) - r["start"], 0.0)
    max_ivl = min(round(interval_days + delta), MAXIMUM_INTERVAL_DAYS)
    min_ivl = min(max(2, round(interval_days - delta)), max_ivl)
    return min_ivl, max_ivl


class FsrsScheduler:
    """O fuzz da lib usa o `random()` global; aqui ele é sorteado com semente, para a prévia
    dos botões e a nota gravada darem o mesmo intervalo."""

    def review(
        self,
        state: SchedulingState,
        rating: Rating,
        now: datetime,
        *,
        desired_retention: float,
        seed: str,
    ) -> SchedulingState:
        if now.utcoffset() != timedelta(0):
            raise ValueError("now must be in UTC")
        card = fsrs.Card(
            card_id=0,  # sem id, a lib gera um a partir do relógio e dorme 1 ms
            state=_TO_STATE[state.phase],
            step=state.step,
            stability=state.stability,
            difficulty=state.difficulty,
            due=state.due_at,
            last_review=state.last_review_at,
        )
        scheduler = fsrs.Scheduler(
            desired_retention=desired_retention,
            learning_steps=LEARNING_STEPS,
            relearning_steps=RELEARNING_STEPS,
            maximum_interval=MAXIMUM_INTERVAL_DAYS,
            enable_fuzzing=False,
        )
        result, _ = scheduler.review_card(card, _TO_RATING[rating], review_datetime=now)

        due = result.due
        if result.state == fsrs.State.Review:
            days = (due - now).days
            if days >= FUZZ_MIN_DAYS:
                low, high = fuzz_range(days)
                draw = random.Random(seed).random()  # noqa: S311 - sorteio de agenda, não segredo
                due = now + timedelta(days=min(math.floor(draw * (high - low + 1)) + low, high))

        return SchedulingState(
            phase=_FROM_STATE[result.state],
            step=result.step,
            stability=result.stability,
            difficulty=result.difficulty,
            due_at=due,
            last_review_at=result.last_review,
        )
