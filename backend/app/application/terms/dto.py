import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from app.application.audio.lookup import AudioRef
from app.application.practice.dto import TermPracticeView
from app.application.review.dto import CardBadgeView, CardReviewView
from app.domain.ai_limits import AiBlock
from app.domain.languages import Language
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
    language: Language


@dataclass(frozen=True)
class SavedTerm:
    created: bool
    term: TermRef
    language: Language
    # Pode ter mudado em outro aparelho desde a busca (RN-007).
    active_language: Language


@dataclass(frozen=True)
class BulkPreview:
    lines: list[ClassifiedLine]
    new: int
    existing: int
    invalid: int
    source_url: str | None
    language: Language


@dataclass(frozen=True)
class BulkSummary:
    terms_created: int
    occurrences_added: int
    lines_ignored: int
    language: Language


@dataclass(frozen=True)
class TermListItem:
    id: uuid.UUID
    text: str
    occurrence_count: int
    created_at: datetime
    last_seen_at: datetime
    status: str
    term_type: str | None
    main_translation: str | None
    merge_pending: bool
    # `None`: termo sem cartão (RF-013).
    review: CardBadgeView | None


@dataclass(frozen=True)
class TermPage:
    items: list[TermListItem]
    total: int
    # Do usuário, independentes do filtro (RF-005, RN-014).
    failed_count: int
    ai_block: AiBlock | None


@dataclass(frozen=True)
class OccurrenceView:
    id: uuid.UUID
    original_text: str
    context_sentence: str | None
    source_url: str | None
    source_timestamp_seconds: int | None
    captured_at: datetime
    sense_index: int | None
    # Só no detalhe do termo; `None` sem enriquecimento ou sem frase (RF-006).
    context_audio: AudioRef | None = None
    context_translation: str | None = None
    source_text_pt: str | None = None
    source_distinction_pt: str | None = None


@dataclass(frozen=True)
class EnrichmentView:
    payload: dict[str, Any]
    edited_by_user: bool
    canonical_form: str


@dataclass(frozen=True)
class SentenceView:
    id: uuid.UUID
    text: str
    translation_pt: str | None
    origin: str
    # Só no detalhe do termo; `None` sem enriquecimento (RF-006).
    audio: AudioRef | None = None


@dataclass(frozen=True)
class MergeProposalView:
    id: uuid.UUID
    text: str
    target_edited: bool


@dataclass(frozen=True)
class TermDetail:
    id: uuid.UUID
    language: Language
    text: str
    notes: str | None
    created_at: datetime
    occurrences: list[OccurrenceView]
    status: str
    ai_block: AiBlock | None  # só para termo na fila
    enrichment: EnrichmentView | None
    sentences: list[SentenceView]
    merge_proposal: MergeProposalView | None
    new_context_pending: bool
    spelling_corrected_from: str | None
    text_confirmed: bool
    review: CardReviewView | None
    # `None` sem enriquecimento (RF-006).
    audio: AudioRef | None
    # Rodadas em que o termo foi sorteado, da mais recente (F-20, RF-016).
    practice_rounds: list[TermPracticeView]
