import itertools
import uuid
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.domain.enrichment import BUSINESS_TZ, CefrLevel, Frequency
from app.domain.review import (
    CardCandidate,
    DayCounters,
    DayGoal,
    Phase,
    ReviewSettings,
    day_goal,
    goal_queue_ids,
    order_new,
    plan_session,
    tomorrow_forecast,
)

# 12:00 em Brasília.
NOW = datetime(2026, 12, 6, 15, 0, tzinfo=UTC)
SETTINGS = ReviewSettings()


def _id(n: int) -> uuid.UUID:
    return uuid.UUID(int=n)


def new_card(
    n: int,
    *,
    ready_days_ago: float = 30,
    frequency: Frequency | None = Frequency.COMMON,
    cefr: CefrLevel | None = CefrLevel.B1,
) -> CardCandidate:
    return CardCandidate(
        id=_id(n),
        phase=Phase.LEARNING,
        reps=0,
        due_at=NOW - timedelta(days=ready_days_ago),
        last_review_at=None,
        term_ready_at=NOW - timedelta(days=ready_days_ago),
        frequency=frequency,
        cefr_level=cefr,
    )


def review_card(n: int, *, due: datetime, interval_days: float = 5) -> CardCandidate:
    return CardCandidate(
        id=_id(n),
        phase=Phase.REVIEW,
        reps=4,
        due_at=due,
        last_review_at=due - timedelta(days=interval_days),
        term_ready_at=NOW - timedelta(days=60),
        frequency=Frequency.COMMON,
        cefr_level=CefrLevel.B1,
    )


def step_card(n: int, *, due: datetime, phase: Phase = Phase.LEARNING) -> CardCandidate:
    return CardCandidate(
        id=_id(n),
        phase=phase,
        reps=1,
        due_at=due,
        last_review_at=NOW - timedelta(minutes=10),
        term_ready_at=NOW - timedelta(days=60),
        frequency=Frequency.COMMON,
        cefr_level=CefrLevel.B1,
    )


def due_reviews(count: int, start: int = 100) -> list[CardCandidate]:
    return [review_card(start + i, due=NOW - timedelta(hours=1 + i)) for i in range(count)]


def plan(
    cards: list[CardCandidate],
    counters: DayCounters | None = None,
    settings: ReviewSettings = SETTINGS,
    now: datetime = NOW,
    *,
    extend: bool = False,
):  # type: ignore[no-untyped-def]
    return plan_session(cards, counters or DayCounters(), settings, now, BUSINESS_TZ, extend=extend)


# --- prioridade (RN-006) ---


def test_due_minute_steps_come_first() -> None:
    cards = [
        new_card(1),
        review_card(2, due=NOW - timedelta(days=1)),
        step_card(3, due=NOW - timedelta(minutes=1)),
        step_card(4, due=NOW + timedelta(minutes=5)),
    ]
    assert plan(cards).next_card_id == _id(3)


def test_oldest_due_minute_step_first() -> None:
    cards = [
        step_card(1, due=NOW - timedelta(minutes=1)),
        step_card(2, due=NOW - timedelta(minutes=8), phase=Phase.RELEARNING),
    ]
    assert plan(cards).next_card_id == _id(2)


def test_reviews_and_new_before_anticipated_steps() -> None:
    ahead = step_card(1, due=NOW + timedelta(minutes=5))
    assert plan([ahead, review_card(2, due=NOW)]).next_card_id == _id(2)
    assert plan([ahead, new_card(3)]).next_card_id == _id(3)


# --- antecipação (RN-005) ---


def test_anticipates_step_up_to_20_minutes_only_without_other_card() -> None:
    at_20 = plan([step_card(1, due=NOW + timedelta(minutes=20))])
    assert at_20.next_card_id == _id(1)
    assert (at_20.summary.total, at_20.summary.reviews) == (1, 1)

    at_21 = plan([step_card(1, due=NOW + timedelta(minutes=21))])
    assert at_21.next_card_id is None
    assert at_21.summary.total == 0


def test_anticipated_not_counted_while_other_cards_remain() -> None:
    cards = [review_card(1, due=NOW), step_card(2, due=NOW + timedelta(minutes=5))]
    result = plan(cards)
    assert result.next_card_id == _id(1)
    assert result.summary.total == 1


def test_only_anticipated_gives_total_and_next_card_consistent() -> None:
    cards = [
        step_card(1, due=NOW + timedelta(minutes=15)),
        step_card(2, due=NOW + timedelta(minutes=3)),
    ]
    result = plan(cards)
    assert result.next_card_id == _id(2)
    assert result.summary.total == 2
    assert result.summary.has_any_card


# --- disponibilidade por data (RN-005, RN-010) ---


def test_review_available_from_midnight_in_brasilia() -> None:
    card = review_card(1, due=datetime(2026, 12, 7, 20, 0, tzinfo=UTC))  # dia 7, 17:00 BRT
    before_midnight = datetime(2026, 12, 7, 2, 59, tzinfo=UTC)
    after_midnight = datetime(2026, 12, 7, 3, 0, tzinfo=UTC)
    assert plan([card], now=before_midnight).next_card_id is None
    assert plan([card], now=after_midnight).next_card_id == _id(1)


def test_future_review_is_not_available() -> None:
    assert plan([review_card(1, due=NOW + timedelta(days=1))]).next_card_id is None


# --- atraso relativo (RN-006) ---


def test_reviews_ordered_by_overdue_relative_to_interval() -> None:
    short = review_card(1, due=NOW - timedelta(days=2), interval_days=2)  # 100%
    long = review_card(2, due=NOW - timedelta(days=3), interval_days=30)  # 10%
    assert plan([long, short]).next_card_id == _id(1)


# --- intercalamento (RN-006 item 3) ---


def _simulate(cards: list[CardCandidate], counters: DayCounters) -> list[str]:
    """Roda a sessão inteira: cada nota tira o cartão e atualiza os contadores."""
    remaining = {c.id: c for c in cards}
    sequence: list[str] = []
    while True:
        result = plan(list(remaining.values()), counters)
        if result.next_card_id is None:
            return sequence
        card = remaining.pop(result.next_card_id)
        if card.reps == 0:
            sequence.append("N")
            counters = replace(counters, new_done=counters.new_done + 1)
        else:
            sequence.append("R")
            counters = replace(counters, reviews_done=counters.reviews_done + 1)


def test_new_cards_spread_among_reviews() -> None:
    cards = due_reviews(23) + [new_card(i) for i in range(1, 9)]
    initial = plan(cards)
    assert (initial.summary.total, initial.summary.reviews, initial.summary.new) == (31, 23, 8)

    sequence = _simulate(cards, DayCounters())
    assert sequence.count("N") == 8
    assert sequence.count("R") == 23
    assert sequence[-1] == "R"
    assert "N" in sequence[:5]
    positions = [i for i, kind in enumerate(sequence) if kind == "N"]
    gaps = [b - a - 1 for a, b in itertools.pairwise(positions)]
    assert all(2 <= gap <= 4 for gap in gaps), sequence


def test_only_new_cards_are_served_in_order() -> None:
    cards = [new_card(1), new_card(2, ready_days_ago=1)]
    assert plan(cards).next_card_id == _id(2)


# --- limites e avalanche (RN-007, RN-009, RF-011) ---


def test_review_limit_moves_the_excess_beyond_limit() -> None:
    settings = replace(SETTINGS, reviews_per_day=10)
    result = plan(due_reviews(15), settings=settings)
    assert (result.summary.reviews, result.summary.beyond_limit) == (10, 5)


def test_avalanche_blocks_new_cards() -> None:
    settings = replace(SETTINGS, reviews_per_day=10)
    result = plan([*due_reviews(11), new_card(1)], settings=settings)
    assert result.summary.new == 0
    assert result.next_card_id != _id(1)


def test_new_cards_enter_when_due_reviews_fit_the_remaining_room() -> None:
    settings = replace(SETTINGS, reviews_per_day=10)
    result = plan([*due_reviews(10), new_card(1)], settings=settings)
    assert result.summary.new == 1


def test_extend_ignores_review_limit_but_not_new_limit() -> None:
    settings = replace(SETTINGS, reviews_per_day=10, new_cards_per_day=2)
    cards = [*due_reviews(15), *(new_card(i) for i in range(1, 6))]
    counters = DayCounters(new_done=2, reviews_done=10)

    normal = plan(cards, counters, settings)
    assert (normal.summary.reviews, normal.summary.beyond_limit) == (0, 15)
    assert normal.next_card_id is None

    extended = plan(cards, counters, settings, extend=True)
    assert (extended.summary.reviews, extended.summary.beyond_limit) == (15, 0)
    assert extended.summary.new == 0
    assert extended.next_card_id is not None


def test_new_limit_zero_serves_only_reviews() -> None:
    settings = replace(SETTINGS, new_cards_per_day=0)
    result = plan([new_card(1), review_card(2, due=NOW)], settings=settings)
    assert result.summary.new == 0
    assert result.next_card_id == _id(2)
    assert plan([new_card(1)], settings=settings).next_card_id is None


def test_day_counters_reduce_the_remaining_room() -> None:
    settings = replace(SETTINGS, reviews_per_day=20, new_cards_per_day=5)
    cards = [*due_reviews(30), *(new_card(i) for i in range(1, 10))]
    result = plan(cards, DayCounters(new_done=3, reviews_done=15), settings)
    assert result.summary.reviews == 5
    assert result.summary.beyond_limit == 25
    assert result.summary.new == 0  # avalanche: 30 vencidas > saldo de 5
    assert (result.summary.done_new, result.summary.done_reviews) == (3, 15)

    fitting = plan([*due_reviews(5), *(new_card(i) for i in range(1, 10))],
                   DayCounters(new_done=3, reviews_done=15), settings)  # fmt: skip
    assert fitting.summary.new == 2


def test_minute_steps_served_even_with_review_limit_exhausted() -> None:
    settings = replace(SETTINGS, reviews_per_day=10)
    cards = [step_card(1, due=NOW - timedelta(minutes=1)), *due_reviews(3)]
    result = plan(cards, DayCounters(reviews_done=10), settings)
    assert result.next_card_id == _id(1)
    assert (result.summary.total, result.summary.beyond_limit) == (1, 3)


# --- ordem dos novos (RN-008) ---


def test_order_new_recent_first_then_frequency_cefr_and_age() -> None:
    cards = [
        new_card(1, ready_days_ago=6.9),
        new_card(2, ready_days_ago=1),
        new_card(3, ready_days_ago=20, frequency=Frequency.RARE, cefr=CefrLevel.A1),
        new_card(4, ready_days_ago=20, frequency=Frequency.VERY_COMMON, cefr=CefrLevel.C2),
        new_card(5, ready_days_ago=20, frequency=Frequency.VERY_COMMON, cefr=CefrLevel.A2),
        new_card(6, ready_days_ago=30, frequency=Frequency.VERY_COMMON, cefr=CefrLevel.A2),
        new_card(7, ready_days_ago=40, frequency=None, cefr=CefrLevel.A1),
        new_card(8, ready_days_ago=40, frequency=Frequency.RARE, cefr=None),
        new_card(9, ready_days_ago=7.1),
    ]
    ordered = [c.id.int for c in order_new(cards, NOW)]
    assert ordered == [2, 1, 6, 5, 4, 9, 3, 8, 7]


# --- previsão (RF-012) ---


def test_tomorrow_forecast() -> None:
    tomorrow_late = datetime(2026, 12, 8, 2, 30, tzinfo=UTC)  # dia 7, 23:30 BRT
    day_after = datetime(2026, 12, 8, 3, 0, tzinfo=UTC)  # dia 8, 00:00 BRT
    cards = [
        review_card(1, due=NOW - timedelta(days=1)),  # vencida hoje, ainda não feita
        review_card(2, due=tomorrow_late),
        review_card(3, due=day_after),
        step_card(4, due=NOW + timedelta(minutes=10)),
        new_card(5),
        new_card(6),
    ]
    assert tomorrow_forecast(cards, SETTINGS, NOW, BUSINESS_TZ) == (3, 2)
    assert tomorrow_forecast(cards, replace(SETTINGS, new_cards_per_day=1), NOW, BUSINESS_TZ) == (
        3,
        1,
    )

    summary = plan(cards).summary
    assert (summary.tomorrow_reviews, summary.tomorrow_new) == (3, 2)


def test_no_candidates() -> None:
    result = plan([])
    assert result.next_card_id is None
    assert result.summary.total == 0
    assert not result.summary.has_any_card


def test_all_done_today_keeps_has_any_card() -> None:
    result = plan([review_card(1, due=NOW + timedelta(days=3))])
    assert result.next_card_id is None
    assert result.summary.has_any_card


# --- próximo cartão provável (RF-009 da E4) ---


def test_upcoming_is_the_next_choice_without_the_current_card() -> None:
    cards = [
        step_card(1, due=NOW - timedelta(minutes=1)),
        *due_reviews(3),
        new_card(2),
        new_card(3, ready_days_ago=1),
    ]
    counters = DayCounters(new_done=1, reviews_done=4)

    result = plan(cards, counters)

    assert result.next_card_id == _id(1)
    rest = [c for c in cards if c.id != result.next_card_id]
    assert result.upcoming_card_id == plan(rest, counters).next_card_id
    assert result.upcoming_card_id is not None


def test_upcoming_uses_the_same_counters_and_limits() -> None:
    settings = replace(SETTINGS, reviews_per_day=11)
    cards = [*due_reviews(3), new_card(1)]
    counters = DayCounters(reviews_done=10)

    result = plan(cards, counters, settings)

    # Saldo de 1 revisão com 2 vencidas restantes: o novo continua bloqueado (RN-009).
    assert result.next_card_id == _id(102)
    assert result.upcoming_card_id == _id(101)
    assert result.summary.beyond_limit == 2


def test_upcoming_none_with_a_single_card() -> None:
    result = plan([new_card(1)])
    assert result.next_card_id == _id(1)
    assert result.upcoming_card_id is None


def test_upcoming_none_without_next_card() -> None:
    assert plan([review_card(1, due=NOW + timedelta(days=3))]).upcoming_card_id is None
    assert plan([]).upcoming_card_id is None


def test_upcoming_may_be_an_anticipated_step() -> None:
    cards = [review_card(1, due=NOW), step_card(2, due=NOW + timedelta(minutes=5))]
    result = plan(cards)
    assert (result.next_card_id, result.upcoming_card_id) == (_id(1), _id(2))
    # O resumo continua sem contar o passo antecipado.
    assert result.summary.total == 1


# --- meta do dia (RN-005, §6.4) ---

GOAL_SETTINGS = replace(SETTINGS, reviews_per_day=10, new_cards_per_day=5)


def graded(*ids: int, extras: tuple[int, ...] = (), reviews_done: int = 0) -> DayCounters:
    return DayCounters(
        reviews_done=reviews_done,
        graded_ids=frozenset(_id(n) for n in (*ids, *extras)),
        extra_ids=frozenset(_id(n) for n in extras),
    )


def goal(cards: list[CardCandidate], counters: DayCounters) -> DayGoal:
    return day_goal(cards, counters, GOAL_SETTINGS, NOW, BUSINESS_TZ)


def done_card(n: int) -> CardCandidate:
    return review_card(n, due=NOW + timedelta(days=3))


def test_goal_counts_done_and_remaining_cards() -> None:
    settings = replace(GOAL_SETTINGS, reviews_per_day=12)
    cards = [done_card(n) for n in range(1, 9)] + due_reviews(4)
    result = day_goal(cards, graded(*range(1, 9), reviews_done=8), settings, NOW, BUSINESS_TZ)
    assert result == DayGoal(done=8, total=12, remaining=4, beyond=0)


def test_goal_card_returning_in_minutes_is_not_done_yet() -> None:
    again = step_card(1, due=NOW + timedelta(minutes=10), phase=Phase.RELEARNING)
    cards = [again, *due_reviews(2)]
    counters = graded(1, reviews_done=1)
    assert goal(cards, counters) == DayGoal(done=0, total=3, remaining=3, beyond=0)

    back = [done_card(1), *due_reviews(2)]
    assert goal(back, counters) == DayGoal(done=1, total=3, remaining=2, beyond=0)


def test_goal_with_the_review_limit_reached_and_extras() -> None:
    done = [done_card(n) for n in range(1, 11)]
    over = due_reviews(18)
    base = graded(*range(1, 11), reviews_done=10)
    assert goal(done + over, base) == DayGoal(done=10, total=10, remaining=0, beyond=18)

    one_extra = graded(*range(1, 11), extras=(100,), reviews_done=11)
    good = [done_card(100), *over[1:]]
    assert goal(done + good, one_extra) == DayGoal(10, 10, 0, 17)

    again = [step_card(100, due=NOW + timedelta(minutes=10), phase=Phase.RELEARNING), *over[1:]]
    assert goal(done + again, one_extra) == DayGoal(10, 10, 0, 18)


def test_goal_with_all_extras_done_does_not_reopen_for_new_cards() -> None:
    cards = [done_card(n) for n in (*range(1, 11), *range(100, 118))]
    cards += [new_card(n) for n in range(200, 205)]
    counters = graded(*range(1, 11), extras=tuple(range(100, 118)), reviews_done=28)
    assert goal(cards, counters) == DayGoal(done=10, total=10, remaining=0, beyond=0)


def test_goal_keeps_a_card_done_today_and_then_suspended() -> None:
    # Suspenso: sai dos candidatos, mas continua em feitos.
    assert goal(due_reviews(1), graded(1, reviews_done=1)) == DayGoal(1, 2, 1, 0)


def test_new_cards_blocked_after_an_extra_only_in_normal_mode() -> None:
    cards = [done_card(1), new_card(2)]
    counters = graded(extras=(1,), reviews_done=1)

    normal = plan(cards, counters)
    assert (normal.summary.new, normal.next_card_id) == (0, None)
    assert goal_queue_ids(cards, counters, SETTINGS, NOW, BUSINESS_TZ) == frozenset()

    extended = plan(cards, counters, extend=True)
    assert (extended.summary.new, extended.next_card_id) == (1, _id(2))

    # Desfazer o único extra libera os novos de novo.
    assert plan(cards).next_card_id == _id(2)


def test_goal_queue_includes_steps_that_can_be_anticipated() -> None:
    cards = [review_card(1, due=NOW), step_card(2, due=NOW + timedelta(minutes=5))]
    assert goal_queue_ids(cards, DayCounters(), SETTINGS, NOW, BUSINESS_TZ) == {_id(1), _id(2)}


def test_summary_goal_and_answers_are_the_same_with_and_without_extend() -> None:
    cards = [*due_reviews(15), new_card(1)]
    counters = replace(graded(2, reviews_done=1), answers=3, correct=2)
    normal = plan(cards, counters, GOAL_SETTINGS).summary
    extended = plan(cards, counters, GOAL_SETTINGS, extend=True).summary
    assert normal.goal == extended.goal == DayGoal(done=1, total=10, remaining=9, beyond=6)
    assert (normal.answers_today, normal.correct_today) == (3, 2)


# --- fuso da conta (F-26, RF-002) ---

MANAUS = ZoneInfo("America/Manaus")
# 23:30 em Manaus no dia 10; 00:30 do dia 11 em Brasília.
BETWEEN_MIDNIGHTS = datetime(2026, 12, 11, 3, 30, tzinfo=UTC)


@pytest.mark.parametrize(("tz", "due_today"), [(MANAUS, True), (BUSINESS_TZ, False)])
def test_review_between_the_two_midnights_follows_the_zone(tz: ZoneInfo, due_today: bool) -> None:
    now = datetime(2026, 12, 10, 15, 0, tzinfo=UTC)
    cards = [review_card(1, due=BETWEEN_MIDNIGHTS)]

    session = plan_session(cards, DayCounters(), SETTINGS, now, tz)

    assert session.next_card_id == (_id(1) if due_today else None)
    assert day_goal(cards, DayCounters(), SETTINGS, now, tz).total == int(due_today)


@pytest.mark.parametrize(("tz", "reviews"), [(MANAUS, 1), (BUSINESS_TZ, 0)])
def test_forecast_of_tomorrow_follows_the_zone(tz: ZoneInfo, reviews: int) -> None:
    now = datetime(2026, 12, 9, 15, 0, tzinfo=UTC)
    cards = [review_card(1, due=BETWEEN_MIDNIGHTS)]

    assert tomorrow_forecast(cards, SETTINGS, now, tz)[0] == reviews
