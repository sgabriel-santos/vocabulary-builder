"""Conferência do convite ao abrir o link (RF-002, RN-004). O token vai no corpo, fora do log."""

from fastapi import APIRouter, Depends, status

from app.api.deps import ClockDep, DbSession, signup_rate_limit
from app.api.v1.schemas.signup import InviteCheckRequest
from app.api.v1.schemas.terms import ErrorResponse
from app.application.accounts.invites import check_invite

router = APIRouter(prefix="/invites", tags=["invites"])


@router.post(
    "/check",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(signup_rate_limit)],
    responses={
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse, "description": "Invalid invite"},
        status.HTTP_429_TOO_MANY_REQUESTS: {"description": "Too many attempts"},
    },
)
async def check(body: InviteCheckRequest, db: DbSession, clock: ClockDep) -> None:
    await check_invite(db, clock, body.token)
