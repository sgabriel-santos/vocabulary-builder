"""Progresso da conta: ofensiva e calendário (F-12). Não dependem do idioma ativo."""

from typing import Annotated, Any

from fastapi import APIRouter, Query, status

from app.api.deps import ClockDep, CurrentUser, DbSession
from app.api.v1.schemas.progress import CalendarResponse, DayMarkOut, ProgressResponse
from app.application.progress.view import get_calendar, get_progress

router = APIRouter(prefix="/progress", tags=["progress"])

_UNAUTHORIZED: dict[int | str, dict[str, Any]] = {
    status.HTTP_401_UNAUTHORIZED: {"description": "Not authenticated"}
}


@router.get("", response_model=ProgressResponse, responses=_UNAUTHORIZED)
async def read(user: CurrentUser, db: DbSession, clock: ClockDep) -> ProgressResponse:
    view = await get_progress(db, user.id, clock.now(), user.time_zone)
    streak = view.streak
    return ProgressResponse(
        today=view.today,
        situation=streak.situation,
        current_streak=streak.current,
        best_streak=streak.best,
        total_days=streak.total_days,
        first_day=streak.first_day,
        week=[DayMarkOut.model_validate(d, from_attributes=True) for d in streak.week],
        time_zone=user.time_zone.key,
    )


@router.get("/calendar", response_model=CalendarResponse, responses=_UNAUTHORIZED)
async def calendar(
    user: CurrentUser,
    db: DbSession,
    month: Annotated[str, Query(pattern=r"^20\d{2}-(0[1-9]|1[0-2])$")],
) -> CalendarResponse:
    year, number = month.split("-")
    days = await get_calendar(db, user.id, int(year), int(number))
    return CalendarResponse(month=month, days=days)
