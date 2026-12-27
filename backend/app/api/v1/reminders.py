"""Lembretes por notificação: estado, ofertas mostradas e registro do aparelho (F-25)."""

from dataclasses import asdict
from typing import Any

from fastapi import APIRouter, status

from app.api.deps import ClockDep, CurrentSessionId, CurrentUser, DbSession, SettingsDep
from app.api.v1.schemas.reminders import (
    PushDeviceRequest,
    ReminderOfferRequest,
    RemindersResponse,
)
from app.api.v1.schemas.terms import ErrorResponse
from app.application.reminders.preferences import (
    ReminderView,
    get_reminders,
    record_offer,
    register_device,
)

router = APIRouter(prefix="/reminders", tags=["reminders"])

_UNAUTHORIZED: dict[int | str, dict[str, Any]] = {
    status.HTTP_401_UNAUTHORIZED: {"description": "Not authenticated"}
}


def _response(view: ReminderView, settings: SettingsDep) -> RemindersResponse:
    return RemindersResponse(**asdict(view), vapid_public_key=settings.vapid_public_key)


@router.get("", response_model=RemindersResponse, responses=_UNAUTHORIZED)
async def read(
    user: CurrentUser, db: DbSession, clock: ClockDep, settings: SettingsDep
) -> RemindersResponse:
    return _response(await get_reminders(db, user.id, clock.now(), user.time_zone), settings)


@router.post("/offers", response_model=RemindersResponse, responses=_UNAUTHORIZED)
async def offer_shown(
    body: ReminderOfferRequest,
    user: CurrentUser,
    db: DbSession,
    clock: ClockDep,
    settings: SettingsDep,
) -> RemindersResponse:
    return _response(
        await record_offer(db, user.id, body.offer, clock.now(), user.time_zone), settings
    )


@router.put(
    "/device",
    response_model=RemindersResponse,
    responses=_UNAUTHORIZED | {status.HTTP_422_UNPROCESSABLE_CONTENT: {"model": ErrorResponse}},
)
async def register(
    body: PushDeviceRequest,
    user: CurrentUser,
    session_id: CurrentSessionId,
    db: DbSession,
    clock: ClockDep,
    settings: SettingsDep,
) -> RemindersResponse:
    view = await register_device(
        db,
        user.id,
        session_id,
        clock.now(),
        user.time_zone,
        endpoint=body.endpoint,
        p256dh=body.p256dh,
        auth=body.auth,
        activate=body.activate,
    )
    return _response(view, settings)
