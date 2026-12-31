"""Tradução das exceções de termos para respostas HTTP com `detail` estruturado."""

from collections.abc import Awaitable, Callable
from typing import cast

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api.v1.schemas.terms import ErrorCode, ErrorInfo, ErrorResponse, TermRef
from app.application.accounts.errors import EmailTaken, InviteInvalid
from app.application.audio.errors import AudioNotFailed, AudioNotFound
from app.application.auth.errors import AccountSuspended, GoogleFlowExpired, GoogleUnavailable
from app.application.enrichment.errors import (
    AiBlocked,
    MergeStale,
    NoEnrichment,
    NoMergeProposal,
    SentenceNotEditable,
    SentenceNotFound,
    TermProcessing,
)
from app.application.exercises.errors import ExerciseStale
from app.application.languages.errors import LanguageAlreadyStudied, LanguageNotStudied
from app.application.practice.errors import (
    EvaluationUnavailable,
    PracticeAttemptNotFound,
    PracticeRequestInvalid,
    PracticeRoundNotFound,
    PracticeTermsUnavailable,
    RecordingNotFound,
    RecordingTooLarge,
    RecordingUnsupported,
)
from app.application.review.errors import (
    CardNotFound,
    CardStale,
    ReviewNotFound,
    UndoUnavailable,
)
from app.application.suggestions.errors import SuggestionUnavailable
from app.application.terms.errors import OccurrenceNotFound, TermConflict, TermNotFound
from app.domain.ai_limits import AiBlock
from app.domain.auth import InvalidEmail, InvalidPassword
from app.domain.enrichment import EnrichmentInputError
from app.domain.languages import LanguageInputError
from app.domain.practice import PracticeInputError
from app.domain.push import InvalidPushTarget
from app.domain.review import ReviewInputError
from app.domain.suggestions import SourceTextInvalid
from app.domain.terms import TermValidationError


def _error(status_code: int, info: ErrorInfo) -> JSONResponse:
    body = ErrorResponse(detail=info).model_dump(mode="json", exclude_none=True)
    return JSONResponse(status_code=status_code, content=body)


async def _validation(_: Request, exc: Exception) -> JSONResponse:
    err = cast(TermValidationError | EnrichmentInputError | PracticeInputError, exc)
    info = ErrorInfo.model_validate({"code": err.code.value, "field": err.field, "max": err.max})
    return _error(status.HTTP_422_UNPROCESSABLE_CONTENT, info)


async def _request_validation(_: Request, exc: Exception) -> JSONResponse:
    """O 422 padrão do FastAPI sem `input` e `ctx`: eles devolvem o que foi enviado, como a
    senha do login e o endereço de push."""
    errors = cast(RequestValidationError, exc).errors()
    detail = [{key: error[key] for key in ("type", "loc", "msg")} for error in errors]
    return JSONResponse({"detail": detail}, status.HTTP_422_UNPROCESSABLE_CONTENT)


async def _language_validation(_: Request, exc: Exception) -> JSONResponse:
    err = cast(LanguageInputError, exc)
    info = ErrorInfo.model_validate({"code": err.code.value, "field": err.field})
    return _error(status.HTTP_422_UNPROCESSABLE_CONTENT, info)


async def _review_validation(_: Request, exc: Exception) -> JSONResponse:
    err = cast(ReviewInputError, exc)
    info = ErrorInfo.model_validate({"code": err.code.value, "field": err.field})
    return _error(status.HTTP_422_UNPROCESSABLE_CONTENT, info)


async def _term_not_found(_: Request, __: Exception) -> JSONResponse:
    return _error(status.HTTP_404_NOT_FOUND, ErrorInfo(code="term_not_found"))


async def _occurrence_not_found(_: Request, __: Exception) -> JSONResponse:
    return _error(status.HTTP_404_NOT_FOUND, ErrorInfo(code="occurrence_not_found"))


async def _conflict(_: Request, exc: Exception) -> JSONResponse:
    ref = cast(TermConflict, exc).existing
    existing = TermRef(id=ref.id, text=ref.text)
    return _error(status.HTTP_409_CONFLICT, ErrorInfo(code="term_conflict", existing_term=existing))


async def _ai_blocked(_: Request, exc: Exception) -> JSONResponse:
    paused = cast(AiBlocked, exc).block is AiBlock.PAUSED
    code: ErrorCode = "ai_paused" if paused else "daily_limit_reached"
    return _error(status.HTTP_409_CONFLICT, ErrorInfo(code=code))


async def _practice_terms_unavailable(_: Request, exc: Exception) -> JSONResponse:
    term_ids = cast(PracticeTermsUnavailable, exc).term_ids
    info = ErrorInfo(code="practice_terms_unavailable", term_ids=term_ids)
    return _error(status.HTTP_409_CONFLICT, info)


async def _recording_too_large(_: Request, exc: Exception) -> JSONResponse:
    info = ErrorInfo(code="recording_too_large", max=cast(RecordingTooLarge, exc).max_bytes)
    return _error(status.HTTP_413_CONTENT_TOO_LARGE, info)


_SIMPLE_ERRORS = {
    AccountSuspended: (status.HTTP_403_FORBIDDEN, "account_suspended"),
    InviteInvalid: (status.HTTP_404_NOT_FOUND, "invite_invalid"),
    EmailTaken: (status.HTTP_409_CONFLICT, "email_taken"),
    InvalidEmail: (status.HTTP_422_UNPROCESSABLE_CONTENT, "invalid_email"),
    # O máximo é barrado no schema: aqui só chega senha curta.
    InvalidPassword: (status.HTTP_422_UNPROCESSABLE_CONTENT, "password_too_short"),
    GoogleFlowExpired: (status.HTTP_404_NOT_FOUND, "google_flow_expired"),
    GoogleUnavailable: (status.HTTP_503_SERVICE_UNAVAILABLE, "google_unavailable"),
    NoEnrichment: (status.HTTP_409_CONFLICT, "no_enrichment"),
    TermProcessing: (status.HTTP_409_CONFLICT, "term_processing"),
    MergeStale: (status.HTTP_409_CONFLICT, "merge_stale"),
    NoMergeProposal: (status.HTTP_409_CONFLICT, "no_merge_proposal"),
    SentenceNotEditable: (status.HTTP_409_CONFLICT, "sentence_not_editable"),
    SentenceNotFound: (status.HTTP_404_NOT_FOUND, "sentence_not_found"),
    CardNotFound: (status.HTTP_404_NOT_FOUND, "card_not_found"),
    CardStale: (status.HTTP_409_CONFLICT, "card_stale"),
    ExerciseStale: (status.HTTP_409_CONFLICT, "exercise_stale"),
    ReviewNotFound: (status.HTTP_404_NOT_FOUND, "review_not_found"),
    UndoUnavailable: (status.HTTP_409_CONFLICT, "undo_unavailable"),
    AudioNotFound: (status.HTTP_404_NOT_FOUND, "audio_not_found"),
    AudioNotFailed: (status.HTTP_409_CONFLICT, "audio_not_failed"),
    InvalidPushTarget: (status.HTTP_422_UNPROCESSABLE_CONTENT, "invalid_push_subscription"),
    PracticeRequestInvalid: (status.HTTP_422_UNPROCESSABLE_CONTENT, "practice_request_invalid"),
    PracticeRoundNotFound: (status.HTTP_404_NOT_FOUND, "practice_round_not_found"),
    PracticeAttemptNotFound: (status.HTTP_404_NOT_FOUND, "practice_attempt_not_found"),
    RecordingNotFound: (status.HTTP_404_NOT_FOUND, "recording_not_found"),
    EvaluationUnavailable: (status.HTTP_503_SERVICE_UNAVAILABLE, "evaluation_unavailable"),
    SourceTextInvalid: (status.HTTP_422_UNPROCESSABLE_CONTENT, "source_text_invalid"),
    SuggestionUnavailable: (status.HTTP_503_SERVICE_UNAVAILABLE, "suggestion_unavailable"),
    LanguageAlreadyStudied: (status.HTTP_409_CONFLICT, "language_already_studied"),
    LanguageNotStudied: (status.HTTP_422_UNPROCESSABLE_CONTENT, "language_not_studied"),
    RecordingUnsupported: (status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "recording_unsupported"),
}


def _simple_handler(
    status_code: int, code: str
) -> Callable[[Request, Exception], Awaitable[JSONResponse]]:
    async def handler(_: Request, __: Exception) -> JSONResponse:
        return _error(status_code, ErrorInfo.model_validate({"code": code}))

    return handler


def register_term_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, _request_validation)
    app.add_exception_handler(TermValidationError, _validation)
    app.add_exception_handler(EnrichmentInputError, _validation)
    app.add_exception_handler(PracticeInputError, _validation)
    app.add_exception_handler(LanguageInputError, _language_validation)
    app.add_exception_handler(PracticeTermsUnavailable, _practice_terms_unavailable)
    app.add_exception_handler(RecordingTooLarge, _recording_too_large)
    app.add_exception_handler(ReviewInputError, _review_validation)
    app.add_exception_handler(TermNotFound, _term_not_found)
    app.add_exception_handler(OccurrenceNotFound, _occurrence_not_found)
    app.add_exception_handler(TermConflict, _conflict)
    app.add_exception_handler(AiBlocked, _ai_blocked)
    for exc_type, (status_code, code) in _SIMPLE_ERRORS.items():
        app.add_exception_handler(exc_type, _simple_handler(status_code, code))
