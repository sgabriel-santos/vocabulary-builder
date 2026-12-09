"""Prática de frases com termos sorteados (F-20)."""

from typing import Any

from fastapi import APIRouter, status

from app.api.deps import (
    AudioConfigDep,
    AudioStorageDep,
    ClockDep,
    CurrentUser,
    DbSession,
    PracticeConfigDep,
    PracticeLLMDep,
    PracticeTTSDep,
    RandomDep,
    SessionFactoryDep,
)
from app.api.v1.schemas.practice import DrawOut, DrawRequest, SubmitOut, SubmitRequest
from app.api.v1.schemas.terms import ErrorResponse
from app.application.practice.draw import draw
from app.application.practice.submit import SubmitCommand, SubmitDeps, submit_attempt

router = APIRouter(prefix="/practice", tags=["practice"])

_ERROR = {"model": ErrorResponse}
_UNAUTHORIZED: dict[int | str, dict[str, Any]] = {
    status.HTTP_401_UNAUTHORIZED: {"description": "Not authenticated"}
}
_SUBMIT_ERRORS: dict[int | str, dict[str, Any]] = {
    status.HTTP_404_NOT_FOUND: _ERROR,
    status.HTTP_409_CONFLICT: _ERROR,
    status.HTTP_422_UNPROCESSABLE_CONTENT: _ERROR,
    status.HTTP_503_SERVICE_UNAVAILABLE: _ERROR,
}


@router.post("/draws", response_model=DrawOut, responses=_UNAUTHORIZED)
async def create_draw(
    body: DrawRequest, user: CurrentUser, db: DbSession, rng: RandomDep
) -> DrawOut:
    """Sorteio inicial, "Sortear de novo" e "Trocar"; nada é gravado (RN-007)."""
    view = await draw(
        db, user.id, count=body.count, exclude_term_ids=body.exclude_term_ids, rng=rng
    )
    return DrawOut.model_validate(view, from_attributes=True)


@router.post(
    "/attempts",
    status_code=status.HTTP_201_CREATED,
    response_model=SubmitOut,
    responses=_UNAUTHORIZED | _SUBMIT_ERRORS,
)
async def create_attempt(
    body: SubmitRequest,
    user: CurrentUser,
    session_factory: SessionFactoryDep,
    llm: PracticeLLMDep,
    tts: PracticeTTSDep,
    storage: AudioStorageDep,
    clock: ClockDep,
    config: PracticeConfigDep,
    audio_config: AudioConfigDep,
) -> SubmitOut:
    """Avalia o texto; o 1º envio cria a rodada (RN-007), os seguintes usam `round_id`."""
    deps = SubmitDeps(session_factory, llm, tts, storage, clock, config, audio_config)
    result = await submit_attempt(
        deps,
        user_id=user.id,
        cmd=SubmitCommand(round_id=body.round_id, term_ids=body.term_ids, text=body.text),
    )
    return SubmitOut.model_validate(result, from_attributes=True)
