"""Sessão de revisão, notas e suspensão (F-06, F-08)."""

import uuid
from typing import Any

from fastapi import APIRouter, status

from app.api.deps import (
    ActiveLanguageDep,
    AudioConfigDep,
    ClockDep,
    CurrentUser,
    DbSession,
    ExerciseConfigDep,
    SchedulerDep,
)
from app.api.v1.schemas.review import (
    CardReviewResponse,
    CardUpdateRequest,
    GradeRequest,
    GradeResponse,
    ReviewSessionResponse,
    UndoRequest,
)
from app.api.v1.schemas.terms import ErrorResponse
from app.application.review.grade import grade_card
from app.application.review.session import get_session
from app.application.review.suspend import set_suspended
from app.application.review.undo import undo_review

router = APIRouter(tags=["review"])

_UNAUTHORIZED: dict[int | str, dict[str, Any]] = {
    status.HTTP_401_UNAUTHORIZED: {"description": "Not authenticated"}
}
_NOT_FOUND: dict[int | str, dict[str, Any]] = {status.HTTP_404_NOT_FOUND: {"model": ErrorResponse}}
_CONFLICT: dict[int | str, dict[str, Any]] = {status.HTTP_409_CONFLICT: {"model": ErrorResponse}}


@router.get("/review/session", response_model=ReviewSessionResponse, responses=_UNAUTHORIZED)
async def read_session(
    user: CurrentUser,
    db: DbSession,
    clock: ClockDep,
    scheduler: SchedulerDep,
    audio_config: AudioConfigDep,
    exercise_config: ExerciseConfigDep,
    language: ActiveLanguageDep,
    extend: bool = False,
) -> ReviewSessionResponse:
    """`extend`: "Continuar revisando", sem o limite de revisões do dia (RF-011)."""
    view = await get_session(
        db,
        scheduler,
        clock.now(),
        user_id=user.id,
        language=language,
        audio_config=audio_config,
        exercise_config=exercise_config,
        extend=extend,
    )
    return ReviewSessionResponse.model_validate(view, from_attributes=True)


@router.post(
    "/cards/{card_id}/reviews",
    response_model=GradeResponse,
    responses=_UNAUTHORIZED | _NOT_FOUND | _CONFLICT,
)
async def grade(
    card_id: uuid.UUID,
    body: GradeRequest,
    user: CurrentUser,
    db: DbSession,
    clock: ClockDep,
    scheduler: SchedulerDep,
    audio_config: AudioConfigDep,
    exercise_config: ExerciseConfigDep,
) -> GradeResponse:
    review_id, view = await grade_card(
        db,
        scheduler,
        clock.now(),
        user_id=user.id,
        card_id=card_id,
        rating=body.rating,
        duration_ms=body.duration_ms,
        version=body.version,
        audio_config=audio_config,
        exercise_config=exercise_config,
        extend=body.extend,
    )
    return GradeResponse(
        review_id=review_id,
        session=ReviewSessionResponse.model_validate(view, from_attributes=True),
    )


@router.post(
    "/reviews/{review_id}/undo",
    response_model=ReviewSessionResponse,
    responses=_UNAUTHORIZED | _NOT_FOUND | _CONFLICT,
)
async def undo(
    review_id: uuid.UUID,
    body: UndoRequest,
    user: CurrentUser,
    db: DbSession,
    clock: ClockDep,
    scheduler: SchedulerDep,
    audio_config: AudioConfigDep,
    exercise_config: ExerciseConfigDep,
) -> ReviewSessionResponse:
    view = await undo_review(
        db,
        scheduler,
        clock.now(),
        user_id=user.id,
        review_id=review_id,
        audio_config=audio_config,
        exercise_config=exercise_config,
        extend=body.extend,
    )
    return ReviewSessionResponse.model_validate(view, from_attributes=True)


@router.patch(
    "/cards/{card_id}",
    response_model=CardReviewResponse,
    responses=_UNAUTHORIZED | _NOT_FOUND,
)
async def update_card(
    card_id: uuid.UUID, body: CardUpdateRequest, user: CurrentUser, db: DbSession, clock: ClockDep
) -> CardReviewResponse:
    view = await set_suspended(
        db, clock.now(), user_id=user.id, card_id=card_id, suspended=body.suspended
    )
    return CardReviewResponse.model_validate(view, from_attributes=True)
