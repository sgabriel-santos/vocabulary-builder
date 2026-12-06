"""Sessão de revisão (F-06, F-08)."""

from typing import Any

from fastapi import APIRouter, status

from app.api.deps import ClockDep, CurrentUser, DbSession, SchedulerDep
from app.api.v1.schemas.review import ReviewSessionResponse
from app.application.review.session import get_session

router = APIRouter(tags=["review"])

_UNAUTHORIZED: dict[int | str, dict[str, Any]] = {
    status.HTTP_401_UNAUTHORIZED: {"description": "Not authenticated"}
}


@router.get("/review/session", response_model=ReviewSessionResponse, responses=_UNAUTHORIZED)
async def read_session(
    user: CurrentUser,
    db: DbSession,
    clock: ClockDep,
    scheduler: SchedulerDep,
    extend: bool = False,
) -> ReviewSessionResponse:
    """`extend`: "Continuar revisando", sem o limite de revisões do dia (RF-011)."""
    view = await get_session(db, scheduler, clock.now(), user_id=user.id, extend=extend)
    return ReviewSessionResponse.model_validate(view, from_attributes=True)
