"""Prática de frases com termos sorteados (F-20)."""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Query, Request, Response, status
from fastapi.responses import FileResponse

from app.api.deps import (
    ActiveLanguageDep,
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
from app.api.v1.schemas.practice import (
    DrawOut,
    DrawRequest,
    RecordingOut,
    RoundDetailOut,
    RoundPageOut,
    SubmitOut,
    SubmitRequest,
)
from app.api.v1.schemas.terms import ErrorResponse
from app.application.practice import history, recording
from app.application.practice.draw import draw
from app.application.practice.errors import RecordingTooLarge
from app.application.practice.submit import SubmitCommand, SubmitDeps, submit_attempt

router = APIRouter(prefix="/practice", tags=["practice"])

_ERROR = {"model": ErrorResponse}
_UNAUTHORIZED: dict[int | str, dict[str, Any]] = {
    status.HTTP_401_UNAUTHORIZED: {"description": "Not authenticated"}
}
_NOT_FOUND: dict[int | str, dict[str, Any]] = {status.HTTP_404_NOT_FOUND: _ERROR}
_SUBMIT_ERRORS: dict[int | str, dict[str, Any]] = {
    status.HTTP_404_NOT_FOUND: _ERROR,
    status.HTTP_409_CONFLICT: _ERROR,
    status.HTTP_422_UNPROCESSABLE_CONTENT: _ERROR,
    status.HTTP_503_SERVICE_UNAVAILABLE: _ERROR,
}
_RECORDING_TYPES = ("audio/mp4", "audio/webm", "audio/ogg")
_RECORDING_BODY: dict[str, Any] = {
    "requestBody": {
        "required": True,
        "content": {
            mime: {"schema": {"type": "string", "format": "binary"}} for mime in _RECORDING_TYPES
        },
    }
}
_RECORDING_UPLOAD_ERRORS: dict[int | str, dict[str, Any]] = {
    status.HTTP_404_NOT_FOUND: _ERROR,
    status.HTTP_413_CONTENT_TOO_LARGE: _ERROR,
    status.HTTP_415_UNSUPPORTED_MEDIA_TYPE: _ERROR,
}
_RECORDING_FILE: dict[int | str, dict[str, Any]] = {
    status.HTTP_200_OK: {
        "content": {mime: {} for mime in _RECORDING_TYPES},
        "description": "Gravação, no formato em que foi enviada",
    }
}
# Cada gravação tem um id novo: o conteúdo de um id nunca muda.
_CACHE_CONTROL = "private, max-age=31536000, immutable"


@router.post("/draws", response_model=DrawOut, responses=_UNAUTHORIZED)
async def create_draw(
    body: DrawRequest,
    user: CurrentUser,
    db: DbSession,
    rng: RandomDep,
    language: ActiveLanguageDep,
) -> DrawOut:
    """Sorteio inicial, "Sortear de novo" e "Trocar"; nada é gravado (RN-007)."""
    view = await draw(
        db, user.id, language, count=body.count, exclude_term_ids=body.exclude_term_ids, rng=rng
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
        tz=user.time_zone,
        cmd=SubmitCommand(round_id=body.round_id, term_ids=body.term_ids, text=body.text),
    )
    return SubmitOut.model_validate(result, from_attributes=True)


@router.get("/rounds", response_model=RoundPageOut, responses=_UNAUTHORIZED)
async def list_rounds(
    user: CurrentUser,
    db: DbSession,
    language: ActiveLanguageDep,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> RoundPageOut:
    """Rodadas da mais recente para a mais antiga, com a última tentativa (RF-014)."""
    page = await history.list_rounds(
        db, user_id=user.id, language=language, limit=limit, offset=offset
    )
    return RoundPageOut.model_validate(page, from_attributes=True)


@router.get(
    "/rounds/{round_id}", response_model=RoundDetailOut, responses=_UNAUTHORIZED | _NOT_FOUND
)
async def get_round(
    round_id: uuid.UUID, user: CurrentUser, db: DbSession, audio_config: AudioConfigDep
) -> RoundDetailOut:
    view = await history.get_round(
        db, user_id=user.id, audio_config=audio_config, round_id=round_id
    )
    return RoundDetailOut.model_validate(view, from_attributes=True)


@router.delete(
    "/rounds/{round_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_UNAUTHORIZED | _NOT_FOUND,
)
async def delete_round(
    round_id: uuid.UUID, user: CurrentUser, db: DbSession, storage: AudioStorageDep
) -> Response:
    await history.delete_round(db, storage, user_id=user.id, round_id=round_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put(
    "/attempts/{attempt_id}/recording",
    response_model=RecordingOut,
    responses=_UNAUTHORIZED | _RECORDING_UPLOAD_ERRORS,
    openapi_extra=_RECORDING_BODY,
)
async def put_recording(
    attempt_id: uuid.UUID,
    request: Request,
    user: CurrentUser,
    db: DbSession,
    storage: AudioStorageDep,
    clock: ClockDep,
    config: PracticeConfigDep,
) -> RecordingOut:
    """Corpo binário cru com o `Content-Type` do áudio; regravar substitui (RN-012)."""
    data = await _read_body(request, config.recording_max_bytes)
    view = await recording.save_recording(
        db,
        storage,
        clock,
        user_id=user.id,
        attempt_id=attempt_id,
        content_type=request.headers.get("content-type"),
        data=data,
    )
    return RecordingOut.model_validate(view, from_attributes=True)


@router.get(
    "/recordings/{recording_id}",
    response_class=FileResponse,
    responses=_RECORDING_FILE | _UNAUTHORIZED | _NOT_FOUND,
)
async def get_recording(
    recording_id: uuid.UUID, user: CurrentUser, db: DbSession, storage: AudioStorageDep
) -> FileResponse:
    path, mime = await recording.recording_file(
        db, storage, user_id=user.id, recording_id=recording_id
    )
    return FileResponse(path, media_type=mime, headers={"Cache-Control": _CACHE_CONTROL})


async def _read_body(request: Request, max_bytes: int) -> bytes:
    """Lê o corpo parando assim que passa do limite (o Caddy não limita o tamanho)."""
    declared = request.headers.get("content-length")
    if declared is not None and declared.isdigit() and int(declared) > max_bytes:
        raise RecordingTooLarge(max_bytes)
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > max_bytes:
            raise RecordingTooLarge(max_bytes)
    return bytes(body)
