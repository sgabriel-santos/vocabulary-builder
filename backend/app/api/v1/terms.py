"""Captura, importação em lote e gestão de termos."""

from typing import Any

from fastapi import APIRouter, status

from app.api.deps import ClockDep, CurrentUser, DbSession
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
    TermRef,
)
from app.application.terms.bulk_import import confirm_bulk_import, preview_bulk_import
from app.application.terms.capture import capture_term
from app.domain.terms import ClassifiedLine, validate_capture

router = APIRouter(prefix="/terms", tags=["terms"])

_UNAUTHORIZED: dict[int | str, dict[str, Any]] = {
    status.HTTP_401_UNAUTHORIZED: {"description": "Not authenticated"}
}
_VALIDATION_ERROR: dict[int | str, dict[str, Any]] = {
    status.HTTP_422_UNPROCESSABLE_CONTENT: {"model": ErrorResponse}
}


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=CaptureResponse,
    responses=_UNAUTHORIZED | _VALIDATION_ERROR,
)
async def capture(
    body: CaptureRequest, user: CurrentUser, db: DbSession, clock: ClockDep
) -> CaptureResponse:
    validated = validate_capture(
        body.term,
        context_sentence=body.context_sentence,
        source_url=body.source_url,
        source_timestamp=body.source_timestamp,
        notes=body.notes,
    )
    result = await capture_term(db, clock, user_id=user.id, capture=validated)
    return CaptureResponse(
        created=result.created,
        term=TermRef(id=result.term.id, text=result.term.text),
        occurrence_id=result.occurrence_id,
    )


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
async def preview_bulk(body: BulkRequest, user: CurrentUser, db: DbSession) -> BulkPreviewResponse:
    preview = await preview_bulk_import(db, user_id=user.id, text=body.text)
    return BulkPreviewResponse(
        lines=[_line_response(c) for c in preview.lines],
        totals=BulkTotals(new=preview.new, existing=preview.existing, invalid=preview.invalid),
    )


@router.post(
    "/bulk",
    response_model=BulkSummaryResponse,
    responses=_UNAUTHORIZED | _VALIDATION_ERROR,
)
async def confirm_bulk(
    body: BulkRequest, user: CurrentUser, db: DbSession, clock: ClockDep
) -> BulkSummaryResponse:
    summary = await confirm_bulk_import(db, clock, user_id=user.id, text=body.text)
    return BulkSummaryResponse(
        terms_created=summary.terms_created,
        occurrences_added=summary.occurrences_added,
        lines_ignored=summary.lines_ignored,
    )
