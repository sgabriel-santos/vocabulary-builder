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
from app.api.v1.schemas.audio import AudioRefOut
from app.api.v1.schemas.review import (
    CardBack,
    CardFront,
    CardReviewResponse,
    CardUpdateRequest,
    ExerciseGrade,
    ExerciseRevealResponse,
    GradeRequest,
    GradeResponse,
    HintRequest,
    HintResponse,
    RevealChoiceRequest,
    RevealGapRequest,
    RevealListeningRequest,
    RevealRequest,
    ReviewSessionResponse,
    ReviewTermRef,
    UndoRequest,
)
from app.api.v1.schemas.terms import ErrorResponse
from app.application.exercises.reveal import (
    RevealChoice,
    RevealGap,
    RevealKind,
    RevealListening,
    RevealSwitch,
    gap_hint,
    reveal_exercise,
)
from app.application.review.grade import GradeExercise, grade_card
from app.application.review.session import get_session
from app.application.review.suspend import set_suspended
from app.application.review.undo import undo_review

router = APIRouter(tags=["review"])

_UNAUTHORIZED: dict[int | str, dict[str, Any]] = {
    status.HTTP_401_UNAUTHORIZED: {"description": "Not authenticated"}
}
_NOT_FOUND: dict[int | str, dict[str, Any]] = {status.HTTP_404_NOT_FOUND: {"model": ErrorResponse}}
_CONFLICT: dict[int | str, dict[str, Any]] = {status.HTTP_409_CONFLICT: {"model": ErrorResponse}}


def _grade_exercise(body: ExerciseGrade | None) -> GradeExercise | None:
    if body is None:
        return None
    return GradeExercise(
        presented=body.presented,
        switched=body.switched,
        choice_index=body.choice_index,
        gap_sentence_id=body.gap_sentence_id,
        parts=body.parts,
        hint_used=body.hint_used,
    )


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
        tz=user.time_zone,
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
        tz=user.time_zone,
        card_id=card_id,
        rating=body.rating,
        duration_ms=body.duration_ms,
        version=body.version,
        audio_config=audio_config,
        exercise_config=exercise_config,
        extend=body.extend,
        exercise=_grade_exercise(body.exercise),
    )
    return GradeResponse(
        review_id=review_id,
        session=ReviewSessionResponse.model_validate(view, from_attributes=True),
    )


def _reveal_kind(body: RevealRequest) -> RevealKind:
    match body:
        case RevealChoiceRequest():
            return RevealChoice(body.choice_index)
        case RevealGapRequest():
            return RevealGap(body.gap_sentence_id, body.parts, body.hint_used)
        case RevealListeningRequest():
            return RevealListening()
        case _:
            return RevealSwitch()


@router.post(
    "/cards/{card_id}/exercise/reveal",
    response_model=ExerciseRevealResponse,
    responses=_UNAUTHORIZED | _NOT_FOUND | _CONFLICT,
)
async def reveal(
    card_id: uuid.UUID,
    body: RevealRequest,
    user: CurrentUser,
    db: DbSession,
    audio_config: AudioConfigDep,
    exercise_config: ExerciseConfigDep,
) -> ExerciseRevealResponse:
    view = await reveal_exercise(
        db,
        user_id=user.id,
        card_id=card_id,
        version=body.version,
        request=_reveal_kind(body),
        audio_config=audio_config,
        exercise_config=exercise_config,
    )
    return ExerciseRevealResponse(
        term=ReviewTermRef.model_validate(view.recognition.term, from_attributes=True),
        front=None
        if view.recognition.front is None
        else CardFront.model_validate(view.recognition.front, from_attributes=True),
        back=CardBack.model_validate(view.recognition.back, from_attributes=True),
        correct_index=view.correct_index,
        result=view.result,
        expected_parts=None if view.expected_parts is None else list(view.expected_parts),
        suggested_rating=view.suggested_rating,
        gap_audio=None
        if view.gap_audio is None
        else AudioRefOut.model_validate(view.gap_audio, from_attributes=True),
    )


@router.post(
    "/cards/{card_id}/exercise/hint",
    response_model=HintResponse,
    responses=_UNAUTHORIZED | _NOT_FOUND | _CONFLICT,
)
async def hint(
    card_id: uuid.UUID,
    body: HintRequest,
    user: CurrentUser,
    db: DbSession,
    audio_config: AudioConfigDep,
    exercise_config: ExerciseConfigDep,
) -> HintResponse:
    hints = await gap_hint(
        db,
        user_id=user.id,
        card_id=card_id,
        version=body.version,
        gap_sentence_id=body.gap_sentence_id,
        audio_config=audio_config,
        exercise_config=exercise_config,
    )
    return HintResponse(hints=hints)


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
        tz=user.time_zone,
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
        db,
        clock.now(),
        user_id=user.id,
        tz=user.time_zone,
        card_id=card_id,
        suspended=body.suspended,
    )
    return CardReviewResponse.model_validate(view, from_attributes=True)
