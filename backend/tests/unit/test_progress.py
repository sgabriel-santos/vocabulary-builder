from datetime import date, timedelta

import pytest

from app.domain.progress import DayMark, StreakSituation, summarize_streak

TODAY = date(2026, 12, 23)  # quarta-feira


def ago(*offsets: int) -> list[date]:
    return [TODAY - timedelta(days=n) for n in offsets]


@pytest.mark.parametrize(
    ("days", "situation", "current", "best"),
    [
        ([], StreakSituation.NEVER, 0, 0),
        (ago(0), StreakSituation.STUDIED_TODAY, 1, 1),
        (ago(1), StreakSituation.PENDING_TODAY, 1, 1),
        (ago(2), StreakSituation.BROKEN, 0, 1),
        (ago(0, 2, 3), StreakSituation.STUDIED_TODAY, 1, 2),  # buraco no meio
        # Recorde igual não é novo.
        (ago(0, 1, 5, 6), StreakSituation.STUDIED_TODAY, 2, 2),
        # Ultrapassado hoje.
        (ago(0, 1, 2, 5, 6), StreakSituation.NEW_RECORD, 3, 3),
        # Ultrapassado ontem.
        (ago(0, 1, 2, 3, 6, 7), StreakSituation.STUDIED_TODAY, 4, 4),
        (ago(1, 2, 3, 6, 7), StreakSituation.PENDING_TODAY, 3, 3),
        # Primeira ofensiva nunca é "novo recorde".
        (ago(0, 1, 2), StreakSituation.STUDIED_TODAY, 3, 3),
    ],
)
def test_streak(days: list[date], situation: StreakSituation, current: int, best: int) -> None:
    result = summarize_streak(days, TODAY)
    assert (result.situation, result.current, result.best) == (situation, current, best)
    assert result.total_days == len(days)
    assert result.first_day == min(days, default=None)


@pytest.mark.parametrize(
    "today",
    [date(2027, 1, 2), date(2026, 12, 2)],  # virada de ano e de mês
)
def test_streak_crosses_month_and_year(today: date) -> None:
    days = [today - timedelta(days=n) for n in range(5)]
    assert summarize_streak(days, today).current == 5


def test_streak_ignores_future_days_and_duplicates() -> None:
    result = summarize_streak([*ago(0, 0), TODAY + timedelta(days=1)], TODAY)
    assert (result.current, result.total_days) == (1, 1)
    assert summarize_streak([TODAY + timedelta(days=1)], TODAY).situation == StreakSituation.NEVER


@pytest.mark.parametrize("today", [date(2026, 12, 21), date(2026, 12, 27)])  # segunda e domingo
def test_week_goes_from_monday_to_sunday(today: date) -> None:
    week = summarize_streak([today], today).week
    assert [d.date for d in week] == [date(2026, 12, 21) + timedelta(days=n) for n in range(7)]
    assert [d for d in week if d.studied] == [DayMark(today, True)]
