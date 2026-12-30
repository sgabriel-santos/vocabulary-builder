"""Regras puras do progresso: ofensiva, recorde e faixa de 7 dias (RN-002, RN-008). Sem I/O."""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum

_DAY = timedelta(days=1)


class StreakSituation(StrEnum):
    NEVER = "never"  # nunca estudou
    BROKEN = "broken"  # nem hoje nem ontem
    PENDING_TODAY = "pending_today"  # ontem sim, hoje ainda não
    STUDIED_TODAY = "studied_today"
    NEW_RECORD = "new_record"  # hoje ultrapassou a maior ofensiva anterior


@dataclass(frozen=True)
class DayMark:
    date: date
    studied: bool


@dataclass(frozen=True)
class StreakSummary:
    situation: StreakSituation
    current: int
    best: int
    total_days: int
    first_day: date | None
    week: tuple[DayMark, ...]  # 7 dias desde o início da ofensiva; depois, os 7 até hoje


@dataclass
class _Run:
    end: date
    size: int


def summarize_streak(days: Collection[date], today: date) -> StreakSummary:
    ordered = sorted(d for d in set(days) if d <= today)
    runs: list[_Run] = []
    for day in ordered:
        if runs and day - runs[-1].end == _DAY:
            runs[-1] = _Run(day, runs[-1].size + 1)
        else:
            runs.append(_Run(day, 1))

    alive = bool(runs) and runs[-1].end >= today - _DAY
    current = runs[-1].size if alive else 0
    previous_best = max((r.size for r in (runs[:-1] if alive else runs)), default=0)

    if not ordered:
        situation = StreakSituation.NEVER
    elif current == 0:
        situation = StreakSituation.BROKEN
    elif ordered[-1] != today:
        situation = StreakSituation.PENDING_TODAY
    elif previous_best > 0 and current == previous_best + 1:
        situation = StreakSituation.NEW_RECORD
    else:
        situation = StreakSituation.STUDIED_TODAY

    # Sem dias perdidos na faixa: antes de 7 dias de ofensiva, o que sobra são dias por vir.
    streak_start = runs[-1].end - _DAY * (current - 1) if alive else today
    week_start = max(streak_start, today - _DAY * 6)
    studied = set(ordered)
    return StreakSummary(
        situation=situation,
        current=current,
        best=max(current, previous_best),
        total_days=len(ordered),
        first_day=ordered[0] if ordered else None,
        week=tuple(
            DayMark(day, day in studied) for day in (week_start + _DAY * i for i in range(7))
        ),
    )
