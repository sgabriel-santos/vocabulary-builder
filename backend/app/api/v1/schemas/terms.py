import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

# Limites só de segurança: as regras de negócio (e seus limites) ficam em domain/terms.py.
_TEXT_FIELD_MAX = 10_000
_BULK_TEXT_MAX = 2_000_000

ErrorCode = Literal[
    "term_required",
    "term_no_alnum",
    "too_long",
    "invalid_url",
    "invalid_timestamp",
    "notes_overflow",
    "batch_too_large",
    "no_valid_lines",
    "term_not_found",
    "occurrence_not_found",
    "term_conflict",
]


class TermRef(BaseModel):
    id: uuid.UUID
    text: str


class ErrorInfo(BaseModel):
    code: ErrorCode
    field: str | None = None
    max: int | None = None
    existing_term: TermRef | None = None


class ErrorResponse(BaseModel):
    detail: ErrorInfo


class CaptureRequest(BaseModel):
    term: str = Field(max_length=_TEXT_FIELD_MAX)
    context_sentence: str | None = Field(default=None, max_length=_TEXT_FIELD_MAX)
    source_url: str | None = Field(default=None, max_length=_TEXT_FIELD_MAX)
    source_timestamp: str | None = Field(default=None, max_length=_TEXT_FIELD_MAX)
    notes: str | None = Field(default=None, max_length=_TEXT_FIELD_MAX)


class CaptureResponse(BaseModel):
    created: bool
    term: TermRef
    occurrence_id: uuid.UUID


class BulkRequest(BaseModel):
    text: str = Field(max_length=_BULK_TEXT_MAX)


class BulkLineError(BaseModel):
    code: ErrorCode
    field: str | None = None
    max: int | None = None


class BulkLineResponse(BaseModel):
    line_number: int
    term: str
    context_sentence: str | None
    status: Literal["new", "existing", "invalid"]
    duplicate_in_batch: bool
    error: BulkLineError | None


class BulkTotals(BaseModel):
    new: int
    existing: int
    invalid: int


class BulkPreviewResponse(BaseModel):
    lines: list[BulkLineResponse]
    totals: BulkTotals


class BulkSummaryResponse(BaseModel):
    terms_created: int
    occurrences_added: int
    lines_ignored: int


class TermListItemResponse(BaseModel):
    id: uuid.UUID
    text: str
    occurrence_count: int
    created_at: datetime
    last_seen_at: datetime


class TermPageResponse(BaseModel):
    items: list[TermListItemResponse]
    total: int


class OccurrenceResponse(BaseModel):
    id: uuid.UUID
    original_text: str
    context_sentence: str | None
    source_url: str | None
    source_timestamp_seconds: int | None
    captured_at: datetime


class TermDetailResponse(BaseModel):
    id: uuid.UUID
    text: str
    notes: str | None
    created_at: datetime
    occurrences: list[OccurrenceResponse]


class TermUpdateRequest(BaseModel):
    """Só os campos presentes no corpo são alterados."""

    term: str | None = Field(default=None, max_length=_TEXT_FIELD_MAX)
    notes: str | None = Field(default=None, max_length=_TEXT_FIELD_MAX)


class OccurrenceUpdateRequest(BaseModel):
    """Substituição completa dos três campos editáveis."""

    context_sentence: str | None = Field(default=None, max_length=_TEXT_FIELD_MAX)
    source_url: str | None = Field(default=None, max_length=_TEXT_FIELD_MAX)
    source_timestamp: str | None = Field(default=None, max_length=_TEXT_FIELD_MAX)
