import uuid
from dataclasses import dataclass
from datetime import datetime

from app.domain.terms import ClassifiedLine


@dataclass(frozen=True)
class TermRef:
    id: uuid.UUID
    text: str


@dataclass(frozen=True)
class CaptureResult:
    created: bool
    term: TermRef
    occurrence_id: uuid.UUID


@dataclass(frozen=True)
class BulkPreview:
    lines: list[ClassifiedLine]
    new: int
    existing: int
    invalid: int


@dataclass(frozen=True)
class BulkSummary:
    terms_created: int
    occurrences_added: int
    lines_ignored: int


@dataclass(frozen=True)
class TermListItem:
    id: uuid.UUID
    text: str
    occurrence_count: int
    created_at: datetime
    last_seen_at: datetime


@dataclass(frozen=True)
class TermPage:
    items: list[TermListItem]
    total: int


@dataclass(frozen=True)
class OccurrenceView:
    id: uuid.UUID
    original_text: str
    context_sentence: str | None
    source_url: str | None
    source_timestamp_seconds: int | None
    captured_at: datetime


@dataclass(frozen=True)
class TermDetail:
    id: uuid.UUID
    text: str
    notes: str | None
    created_at: datetime
    occurrences: list[OccurrenceView]
