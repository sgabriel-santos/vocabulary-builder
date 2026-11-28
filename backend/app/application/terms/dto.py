import uuid
from dataclasses import dataclass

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
