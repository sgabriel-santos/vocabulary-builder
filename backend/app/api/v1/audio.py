"""Arquivos de áudio dos termos e das frases e "Gerar áudio de novo" (F-11)."""

import uuid
from typing import Any

from fastapi import APIRouter, status
from fastapi.responses import FileResponse

from app.api.deps import AudioStorageDep, ClockDep, CurrentUser, DbSession
from app.api.v1.schemas.audio import AudioRefOut
from app.api.v1.schemas.terms import ErrorResponse
from app.application.audio.retry import retry_audio
from app.application.audio.serve import audio_file

router = APIRouter(prefix="/audio", tags=["audio"])

_ERROR = {"model": ErrorResponse}
_UNAUTHORIZED: dict[int | str, dict[str, Any]] = {
    status.HTTP_401_UNAUTHORIZED: {"description": "Not authenticated"}
}
_NOT_FOUND: dict[int | str, dict[str, Any]] = {status.HTTP_404_NOT_FOUND: _ERROR}
_CONFLICT: dict[int | str, dict[str, Any]] = {status.HTTP_409_CONFLICT: _ERROR}
_AUDIO_FILE: dict[int | str, dict[str, Any]] = {
    status.HTTP_200_OK: {"content": {"audio/mpeg": {}}, "description": "Arquivo MP3"}
}
# O conteúdo de um id nunca muda: o texto novo ganha outro clip.
_CACHE_CONTROL = "private, max-age=31536000, immutable"


@router.get(
    "/{clip_id}",
    response_class=FileResponse,
    responses=_AUDIO_FILE | _UNAUTHORIZED | _NOT_FOUND,
)
async def get_audio(
    clip_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    clock: ClockDep,
    storage: AudioStorageDep,
) -> FileResponse:
    path = await audio_file(db, storage, user_id=user.id, clip_id=clip_id, now=clock.now())
    return FileResponse(path, media_type="audio/mpeg", headers={"Cache-Control": _CACHE_CONTROL})


@router.post(
    "/{clip_id}/retry",
    response_model=AudioRefOut,
    responses=_UNAUTHORIZED | _NOT_FOUND | _CONFLICT,
)
async def retry(
    clip_id: uuid.UUID, user: CurrentUser, db: DbSession, clock: ClockDep
) -> AudioRefOut:
    ref = await retry_audio(db, user_id=user.id, clip_id=clip_id, now=clock.now())
    return AudioRefOut.model_validate(ref, from_attributes=True)
