"""Captura, importação em lote e gestão de termos."""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Query, Response, status

from app.api.deps import (
    ActiveLanguageDep,
    AudioConfigDep,
    ClockDep,
    CurrentUser,
    DbSession,
    SessionFactoryDep,
    SuggestionConfigDep,
    SuggestionLLMDep,
)
from app.api.v1.schemas.terms import (
    BulkLineError,
    BulkLineResponse,
    BulkPreviewResponse,
    BulkRequest,
    BulkSummaryResponse,
    BulkTotals,
    CaptureRequest,
    CaptureResponse,
    ErrorResponse,
    OccurrenceResponse,
    OccurrenceUpdateRequest,
    SaveFromPortugueseRequest,
    SaveFromPortugueseResponse,
    SuggestionRequest,
    SuggestionsResponse,
    TermCountsResponse,
    TermDetailResponse,
    TermPageResponse,
    TermRef,
    TermUpdateRequest,
)
from app.application.suggestions.suggest import SuggestDeps, suggest_terms
from app.application.terms.bulk_import import confirm_bulk_import, preview_bulk_import
from app.application.terms.capture import capture_term
from app.application.terms.counts import count_terms
from app.application.terms.delete_occurrence import delete_occurrence
from app.application.terms.delete_term import delete_term
from app.application.terms.get_term import get_term
from app.application.terms.list_terms import MasteryFilter, StatusFilter, TermSort, list_terms
from app.application.terms.save_from_portuguese import save_from_portuguese
from app.application.terms.update_occurrence import update_occurrence
from app.application.terms.update_term import UNSET, update_term
from app.domain.terms import ClassifiedLine, validate_capture

router = APIRouter(prefix="/terms", tags=["terms"])

_UNAUTHORIZED: dict[int | str, dict[str, Any]] = {
    status.HTTP_401_UNAUTHORIZED: {"description": "Not authenticated"}
}
_VALIDATION_ERROR: dict[int | str, dict[str, Any]] = {
    status.HTTP_422_UNPROCESSABLE_CONTENT: {"model": ErrorResponse}
}
_NOT_FOUND: dict[int | str, dict[str, Any]] = {status.HTTP_404_NOT_FOUND: {"model": ErrorResponse}}
_CONFLICT: dict[int | str, dict[str, Any]] = {status.HTTP_409_CONFLICT: {"model": ErrorResponse}}


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=CaptureResponse,
    responses=_UNAUTHORIZED | _VALIDATION_ERROR,
)
async def capture(
    body: CaptureRequest,
    user: CurrentUser,
    db: DbSession,
    clock: ClockDep,
    language: ActiveLanguageDep,
) -> CaptureResponse:
    validated = validate_capture(
        body.term,
        context_sentence=body.context_sentence,
        source_url=body.source_url,
        source_timestamp=body.source_timestamp,
        notes=body.notes,
    )
    result = await capture_term(db, clock, user_id=user.id, language=language, capture=validated)
    return CaptureResponse(
        created=result.created,
        term=TermRef(id=result.term.id, text=result.term.text),
        occurrence_id=result.occurrence_id,
        language=result.language,
    )


@router.post(
    "/suggestions",
    response_model=SuggestionsResponse,
    responses=_UNAUTHORIZED
    | _VALIDATION_ERROR
    | _CONFLICT
    | {status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse}},
)
async def suggestions(
    body: SuggestionRequest,
    response: Response,
    user: CurrentUser,
    db: DbSession,
    session_factory: SessionFactoryDep,
    llm: SuggestionLLMDep,
    clock: ClockDep,
    config: SuggestionConfigDep,
) -> SuggestionsResponse:
    """Sugestões no idioma de estudo para um texto em português; nada é salvo."""
    # A sessão da autenticação não segura uma conexão enquanto a IA responde.
    await db.commit()
    result = await suggest_terms(
        SuggestDeps(session_factory, llm, clock, config),
        user_id=user.id,
        language=body.language,
        raw_text=body.text,
    )
    response.headers["Cache-Control"] = "no-store"
    return SuggestionsResponse.model_validate(result, from_attributes=True)


@router.post(
    "/from-portuguese",
    response_model=SaveFromPortugueseResponse,
    responses=_UNAUTHORIZED | _VALIDATION_ERROR,
)
async def save_suggestion(
    body: SaveFromPortugueseRequest, user: CurrentUser, db: DbSession, clock: ClockDep
) -> SaveFromPortugueseResponse:
    """Salva a sugestão escolhida no idioma em que a busca foi feita."""
    result = await save_from_portuguese(
        db,
        clock,
        user_id=user.id,
        language=body.language,
        term=body.term,
        source_text=body.source_text,
        distinction=body.distinction,
    )
    return SaveFromPortugueseResponse.model_validate(result, from_attributes=True)


def _line_response(classified: ClassifiedLine) -> BulkLineResponse:
    line, error = classified.line, classified.line.error
    return BulkLineResponse(
        line_number=line.line_number,
        term=line.term,
        context_sentence=line.context_sentence,
        status=classified.status.value,
        duplicate_in_batch=classified.duplicate_in_batch,
        error=BulkLineError.model_validate(
            {"code": error.code.value, "field": error.field, "max": error.max}
        )
        if error
        else None,
    )


@router.post(
    "/bulk/preview",
    response_model=BulkPreviewResponse,
    responses=_UNAUTHORIZED | _VALIDATION_ERROR,
)
async def preview_bulk(
    body: BulkRequest, user: CurrentUser, db: DbSession, language: ActiveLanguageDep
) -> BulkPreviewResponse:
    preview = await preview_bulk_import(
        db, user_id=user.id, language=language, text=body.text, source_url=body.source_url
    )
    return BulkPreviewResponse(
        lines=[_line_response(c) for c in preview.lines],
        totals=BulkTotals(new=preview.new, existing=preview.existing, invalid=preview.invalid),
        source_url=preview.source_url,
        language=preview.language,
    )


@router.post(
    "/bulk",
    response_model=BulkSummaryResponse,
    responses=_UNAUTHORIZED | _VALIDATION_ERROR,
)
async def confirm_bulk(
    body: BulkRequest,
    user: CurrentUser,
    db: DbSession,
    clock: ClockDep,
    language: ActiveLanguageDep,
) -> BulkSummaryResponse:
    summary = await confirm_bulk_import(
        db,
        clock,
        user_id=user.id,
        language=language,
        text=body.text,
        source_url=body.source_url,
    )
    return BulkSummaryResponse(
        terms_created=summary.terms_created,
        occurrences_added=summary.occurrences_added,
        lines_ignored=summary.lines_ignored,
        language=summary.language,
    )


@router.get("", response_model=TermPageResponse, responses=_UNAUTHORIZED)
async def search(
    user: CurrentUser,
    db: DbSession,
    clock: ClockDep,
    language: ActiveLanguageDep,
    q: Annotated[str | None, Query(max_length=200)] = None,
    sort: TermSort = "recent",
    status_filter: Annotated[StatusFilter, Query(alias="status")] = "all",
    mastery: MasteryFilter = "all",
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> TermPageResponse:
    page = await list_terms(
        db,
        user_id=user.id,
        tz=user.time_zone,
        language=language,
        q=q,
        sort=sort,
        status=status_filter,
        mastery=mastery,
        limit=limit,
        offset=offset,
        now=clock.now(),
    )
    return TermPageResponse.model_validate(page, from_attributes=True)


# Antes de "/{term_id}": depois dela, "counts" seria lido como UUID (422).
@router.get("/counts", response_model=TermCountsResponse, responses=_UNAUTHORIZED)
async def counts(
    user: CurrentUser, db: DbSession, language: ActiveLanguageDep
) -> TermCountsResponse:
    result = await count_terms(db, user_id=user.id, language=language)
    return TermCountsResponse.model_validate(result, from_attributes=True)


@router.get("/{term_id}", response_model=TermDetailResponse, responses=_UNAUTHORIZED | _NOT_FOUND)
async def detail(
    term_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    clock: ClockDep,
    audio_config: AudioConfigDep,
) -> TermDetailResponse:
    term = await get_term(
        db,
        user_id=user.id,
        term_id=term_id,
        tz=user.time_zone,
        now=clock.now(),
        audio_config=audio_config,
    )
    return TermDetailResponse.model_validate(term, from_attributes=True)


@router.patch(
    "/{term_id}",
    response_model=TermDetailResponse,
    responses=_UNAUTHORIZED | _NOT_FOUND | _CONFLICT | _VALIDATION_ERROR,
)
async def update(
    term_id: uuid.UUID,
    body: TermUpdateRequest,
    user: CurrentUser,
    db: DbSession,
    clock: ClockDep,
    audio_config: AudioConfigDep,
) -> TermDetailResponse:
    present = body.model_fields_set
    term = await update_term(
        db,
        clock,
        user_id=user.id,
        tz=user.time_zone,
        term_id=term_id,
        term_raw=body.term if "term" in present else UNSET,
        notes_raw=body.notes if "notes" in present else UNSET,
        audio_config=audio_config,
    )
    return TermDetailResponse.model_validate(term, from_attributes=True)


@router.delete(
    "/{term_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    responses=_UNAUTHORIZED | _NOT_FOUND,
)
async def remove(term_id: uuid.UUID, user: CurrentUser, db: DbSession) -> None:
    await delete_term(db, user_id=user.id, term_id=term_id)


@router.put(
    "/{term_id}/occurrences/{occurrence_id}",
    response_model=OccurrenceResponse,
    responses=_UNAUTHORIZED | _NOT_FOUND | _VALIDATION_ERROR,
)
async def edit_occurrence(
    term_id: uuid.UUID,
    occurrence_id: uuid.UUID,
    body: OccurrenceUpdateRequest,
    user: CurrentUser,
    db: DbSession,
) -> OccurrenceResponse:
    occurrence = await update_occurrence(
        db,
        user_id=user.id,
        term_id=term_id,
        occurrence_id=occurrence_id,
        context_sentence=body.context_sentence,
        source_url=body.source_url,
        source_timestamp=body.source_timestamp,
    )
    return OccurrenceResponse.model_validate(occurrence, from_attributes=True)


@router.delete(
    "/{term_id}/occurrences/{occurrence_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    responses=_UNAUTHORIZED | _NOT_FOUND,
)
async def remove_occurrence(
    term_id: uuid.UUID, occurrence_id: uuid.UUID, user: CurrentUser, db: DbSession
) -> None:
    await delete_occurrence(db, user_id=user.id, term_id=term_id, occurrence_id=occurrence_id)
