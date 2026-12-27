"""Fuso informado pelo aparelho (F-26)."""

from dataclasses import asdict

from fastapi import APIRouter, status

from app.api.deps import ClockDep, CurrentUser, DbSession
from app.api.v1.schemas.time_zone import TimeZoneRequest, TimeZoneResponse
from app.application.time_zone import report_time_zone

router = APIRouter(prefix="/time-zone", tags=["time-zone"])


@router.put(
    "",
    response_model=TimeZoneResponse,
    responses={status.HTTP_401_UNAUTHORIZED: {"description": "Not authenticated"}},
)
async def report(
    body: TimeZoneRequest, user: CurrentUser, db: DbSession, clock: ClockDep
) -> TimeZoneResponse:
    result = await report_time_zone(
        db, user.id, clock.now(), reported=body.time_zone, device=body.device
    )
    return TimeZoneResponse(**asdict(result))
