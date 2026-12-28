import datetime as dt

from pydantic import BaseModel, Field

from app.domain.progress import StreakSituation


class DayMarkOut(BaseModel):
    date: dt.date
    studied: bool


class ProgressResponse(BaseModel):
    today: dt.date
    situation: StreakSituation
    current_streak: int
    best_streak: int
    total_days: int
    first_day: dt.date | None
    week: list[DayMarkOut]
    time_zone: str = Field(description="Região IANA efetiva da conta")


class CalendarResponse(BaseModel):
    month: str
    days: list[dt.date]
