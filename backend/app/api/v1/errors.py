"""Tradução das exceções de termos para respostas HTTP com `detail` estruturado."""

from typing import cast

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.api.v1.schemas.terms import ErrorInfo, ErrorResponse, TermRef
from app.application.terms.errors import OccurrenceNotFound, TermConflict, TermNotFound
from app.domain.terms import TermValidationError


def _error(status_code: int, info: ErrorInfo) -> JSONResponse:
    body = ErrorResponse(detail=info).model_dump(mode="json", exclude_none=True)
    return JSONResponse(status_code=status_code, content=body)


async def _validation(_: Request, exc: Exception) -> JSONResponse:
    err = cast(TermValidationError, exc)
    info = ErrorInfo.model_validate({"code": err.code.value, "field": err.field, "max": err.max})
    return _error(status.HTTP_422_UNPROCESSABLE_CONTENT, info)


async def _term_not_found(_: Request, __: Exception) -> JSONResponse:
    return _error(status.HTTP_404_NOT_FOUND, ErrorInfo(code="term_not_found"))


async def _occurrence_not_found(_: Request, __: Exception) -> JSONResponse:
    return _error(status.HTTP_404_NOT_FOUND, ErrorInfo(code="occurrence_not_found"))


async def _conflict(_: Request, exc: Exception) -> JSONResponse:
    ref = cast(TermConflict, exc).existing
    existing = TermRef(id=ref.id, text=ref.text)
    return _error(status.HTTP_409_CONFLICT, ErrorInfo(code="term_conflict", existing_term=existing))


def register_term_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(TermValidationError, _validation)
    app.add_exception_handler(TermNotFound, _term_not_found)
    app.add_exception_handler(OccurrenceNotFound, _occurrence_not_found)
    app.add_exception_handler(TermConflict, _conflict)
