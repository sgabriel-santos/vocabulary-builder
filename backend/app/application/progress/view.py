"""Leitura do progresso da conta: ofensiva e calendário (RF-008, RF-009, RN-003)."""

import uuid
from dataclasses import dataclass
from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import StudyDay
from app.domain.progress import StreakSummary, summarize_streak
from app.domain.time_zones import local_date


@dataclass(frozen=True)
class ProgressView:
    today: date
    streak: StreakSummary


async def get_progress(
    db: AsyncSession, user_id: uuid.UUID, now: datetime, tz: ZoneInfo
) -> ProgressView:
    today = local_date(now, tz)
    days = (await db.scalars(select(StudyDay.day).where(StudyDay.user_id == user_id))).all()
    return ProgressView(today=today, streak=summarize_streak(days, today))


async def get_calendar(db: AsyncSession, user_id: uuid.UUID, year: int, month: int) -> list[date]:
    """Dias estudados do mês, em ordem crescente."""
    start = date(year, month, 1)
    end = date(year + month // 12, month % 12 + 1, 1)
    days = await db.scalars(
        select(StudyDay.day)
        .where(StudyDay.user_id == user_id, StudyDay.day >= start, StudyDay.day < end)
        .order_by(StudyDay.day)
    )
    return list(days)
