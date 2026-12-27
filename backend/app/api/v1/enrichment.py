"""Edição do enriquecimento, frases próprias, reprocessamento e fusão de termos."""

import uuid
from typing import Any

from fastapi import APIRouter, Response, status

from app.api.deps import ActiveLanguageDep, AudioConfigDep, ClockDep, CurrentUser, DbSession
from app.api.v1.schemas.enrichment import (
    EnrichmentPatchRequest,
    MergeRequest,
    ReprocessFailedResponse,
    SentenceRequest,
    SentenceResponse,
)
from app.api.v1.schemas.terms import ErrorResponse, TermDetailResponse
from app.application.enrichment.edit import edit_enrichment
from app.application.enrichment.merge import dismiss_merge, merge_terms
from app.application.enrichment.reprocess import reprocess_failed, reprocess_term
from app.application.enrichment.sentences import add_sentence, delete_sentence, update_sentence
from app.domain.enrichment_schema import EnrichmentPatch, SensePatch

router = APIRouter(prefix="/terms", tags=["enrichment"])

_ERROR = {"model": ErrorResponse}
_UNAUTHORIZED: dict[int | str, dict[str, Any]] = {
    status.HTTP_401_UNAUTHORIZED: {"description": "Not authenticated"}
}
_NOT_FOUND: dict[int | str, dict[str, Any]] = {status.HTTP_404_NOT_FOUND: _ERROR}
_CONFLICT: dict[int | str, dict[str, Any]] = {status.HTTP_409_CONFLICT: _ERROR}
_VALIDATION_ERROR: dict[int | str, dict[str, Any]] = {status.HTTP_422_UNPROCESSABLE_CONTENT: _ERROR}


def _detail(term: object) -> TermDetailResponse:
    return TermDetailResponse.model_validate(term, from_attributes=True)


@router.patch(
    "/{term_id}/enrichment",
    response_model=TermDetailResponse,
    responses=_UNAUTHORIZED | _NOT_FOUND | _CONFLICT | _VALIDATION_ERROR,
)
async def edit(
    term_id: uuid.UUID,
    body: EnrichmentPatchRequest,
    user: CurrentUser,
    db: DbSession,
    clock: ClockDep,
    audio_config: AudioConfigDep,
) -> TermDetailResponse:
    patch = EnrichmentPatch(
        senses=tuple(
            SensePatch(s.index, s.definition, s.definition_pt, s.translation_pt)
            for s in body.senses
        ),
        pronunciation=body.pronunciation,
        term_type=body.term_type,
        register=body.register_,
    )
    term = await edit_enrichment(
        db,
        user_id=user.id,
        tz=user.time_zone,
        term_id=term_id,
        patch=patch,
        now=clock.now(),
        audio_config=audio_config,
    )
    return _detail(term)


@router.post(
    "/{term_id}/sentences",
    status_code=status.HTTP_201_CREATED,
    response_model=SentenceResponse,
    responses=_UNAUTHORIZED | _NOT_FOUND | _CONFLICT | _VALIDATION_ERROR,
)
async def create_sentence(
    term_id: uuid.UUID, body: SentenceRequest, user: CurrentUser, db: DbSession, clock: ClockDep
) -> SentenceResponse:
    sentence = await add_sentence(
        db,
        clock,
        user_id=user.id,
        term_id=term_id,
        text=body.text,
        translation_pt=body.translation_pt,
    )
    return SentenceResponse.model_validate(sentence, from_attributes=True)


@router.patch(
    "/{term_id}/sentences/{sentence_id}",
    response_model=SentenceResponse,
    responses=_UNAUTHORIZED | _NOT_FOUND | _CONFLICT | _VALIDATION_ERROR,
)
async def edit_sentence(
    term_id: uuid.UUID,
    sentence_id: uuid.UUID,
    body: SentenceRequest,
    user: CurrentUser,
    db: DbSession,
) -> SentenceResponse:
    sentence = await update_sentence(
        db,
        user_id=user.id,
        term_id=term_id,
        sentence_id=sentence_id,
        text=body.text,
        translation_pt=body.translation_pt,
    )
    return SentenceResponse.model_validate(sentence, from_attributes=True)


@router.delete(
    "/{term_id}/sentences/{sentence_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    responses=_UNAUTHORIZED | _NOT_FOUND,
)
async def remove_sentence(
    term_id: uuid.UUID, sentence_id: uuid.UUID, user: CurrentUser, db: DbSession
) -> None:
    await delete_sentence(db, user_id=user.id, term_id=term_id, sentence_id=sentence_id)


@router.post(
    "/reprocess-failed",
    response_model=ReprocessFailedResponse,
    responses=_UNAUTHORIZED | _CONFLICT,
)
async def reprocess_all_failed(
    user: CurrentUser, db: DbSession, clock: ClockDep, language: ActiveLanguageDep
) -> ReprocessFailedResponse:
    requeued = await reprocess_failed(db, clock, user_id=user.id, language=language)
    return ReprocessFailedResponse(requeued=requeued)


@router.post(
    "/{term_id}/reprocess",
    response_model=TermDetailResponse,
    responses=_UNAUTHORIZED | _NOT_FOUND | _CONFLICT,
)
async def reprocess(
    term_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    clock: ClockDep,
    audio_config: AudioConfigDep,
) -> TermDetailResponse:
    term = await reprocess_term(
        db, clock, user_id=user.id, tz=user.time_zone, term_id=term_id, audio_config=audio_config
    )
    return _detail(term)


@router.post(
    "/{term_id}/merge",
    response_model=TermDetailResponse,
    responses=_UNAUTHORIZED | _NOT_FOUND | _CONFLICT | _VALIDATION_ERROR,
)
async def merge(
    term_id: uuid.UUID,
    body: MergeRequest,
    user: CurrentUser,
    db: DbSession,
    clock: ClockDep,
    audio_config: AudioConfigDep,
) -> TermDetailResponse:
    survivor = await merge_terms(
        db,
        clock,
        user_id=user.id,
        tz=user.time_zone,
        absorbed_id=term_id,
        target_id=body.target_id,
        target_text=body.target_text,
        audio_config=audio_config,
    )
    return _detail(survivor)


@router.post(
    "/{term_id}/merge/dismiss",
    response_model=TermDetailResponse,
    responses=_UNAUTHORIZED | _NOT_FOUND | _CONFLICT,
)
async def dismiss(
    term_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    clock: ClockDep,
    audio_config: AudioConfigDep,
) -> TermDetailResponse:
    term = await dismiss_merge(
        db,
        user_id=user.id,
        tz=user.time_zone,
        term_id=term_id,
        now=clock.now(),
        audio_config=audio_config,
    )
    return _detail(term)
