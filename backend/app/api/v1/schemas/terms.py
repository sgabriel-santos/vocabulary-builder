import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.api.v1.schemas.audio import AudioRefOut
from app.api.v1.schemas.enrichment import (
    EnrichmentResponse,
    MergeProposalResponse,
    SentenceResponse,
)
from app.api.v1.schemas.practice import TermPracticeOut
from app.api.v1.schemas.review import CardReviewResponse, TermReviewBadge
from app.domain.ai_limits import AiBlock
from app.domain.enrichment_schema import SpeechLevel
from app.domain.languages import Language
from app.domain.suggestions import SuggestionOutcome
from app.domain.terms import TermStatus, TermType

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
    "field_required",
    "invalid_sense",
    "no_enrichment",
    "term_processing",
    "daily_limit_reached",
    "ai_paused",
    "merge_stale",
    "no_merge_proposal",
    "sentence_required",
    "sentence_not_found",
    "sentence_not_editable",
    "invalid_cefr",
    "invalid_interest_topic",
    "invalid_retention",
    "invalid_new_per_day",
    "invalid_reviews_per_day",
    "invalid_mastered_threshold",
    "invalid_leech_threshold",
    "invalid_gap_parts",
    "exercise_stale",
    "invalid_push_subscription",
    "card_not_found",
    "card_stale",
    "review_not_found",
    "undo_unavailable",
    "audio_not_found",
    "audio_not_failed",
    "text_required",
    "practice_request_invalid",
    "practice_round_not_found",
    "practice_attempt_not_found",
    "recording_not_found",
    "practice_terms_unavailable",
    "evaluation_unavailable",
    "recording_too_large",
    "recording_unsupported",
    "invalid_term_type",
    "invalid_language",
    "language_not_studied",
    "language_already_studied",
    "account_suspended",
    "invite_invalid",
    "email_taken",
    "invalid_email",
    "password_too_short",
    "google_unavailable",
    "google_flow_expired",
    "source_text_invalid",
    "suggestion_unavailable",
]


class TermRef(BaseModel):
    id: uuid.UUID
    text: str


class ErrorInfo(BaseModel):
    code: ErrorCode
    field: str | None = None
    max: int | None = None
    existing_term: TermRef | None = None
    # `practice_terms_unavailable`: termos que deixaram de ser elegíveis.
    term_ids: list[uuid.UUID] | None = None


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
    language: Language


class SuggestionRequest(BaseModel):
    language: Language
    text: str = Field(max_length=_TEXT_FIELD_MAX)


class SuggestionResponse(BaseModel):
    expression: str
    explanation_pt: str | None
    distinction_pt: str | None
    romanization: str | None
    speech_level: SpeechLevel | None
    existing_term: TermRef | None


class SuggestionsResponse(BaseModel):
    language: Language
    outcome: SuggestionOutcome
    suggestions: list[SuggestionResponse]


class SaveFromPortugueseRequest(BaseModel):
    language: Language
    term: str = Field(max_length=_TEXT_FIELD_MAX)
    source_text: str = Field(max_length=_TEXT_FIELD_MAX)
    distinction: str | None = Field(default=None, max_length=_TEXT_FIELD_MAX)


class SaveFromPortugueseResponse(BaseModel):
    created: bool
    term: TermRef
    language: Language
    active_language: Language


class BulkRequest(BaseModel):
    text: str = Field(max_length=_BULK_TEXT_MAX)
    source_url: str | None = Field(default=None, max_length=_TEXT_FIELD_MAX)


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
    source_url: str | None
    language: Language


class BulkSummaryResponse(BaseModel):
    terms_created: int
    occurrences_added: int
    lines_ignored: int
    language: Language


class TermListItemResponse(BaseModel):
    id: uuid.UUID
    text: str
    occurrence_count: int
    created_at: datetime
    last_seen_at: datetime
    status: TermStatus
    term_type: TermType | None
    main_translation: str | None
    merge_pending: bool
    review: TermReviewBadge | None = Field(description="Nulo quando o termo não tem cartão")


class TermCountsResponse(BaseModel):
    total: int
    new: int
    learning: int
    review: int
    mastered: int
    leech: int
    suspended: int
    processing: int
    failed: int
    unrecognized: int
    merge_pending: int


class TermPageResponse(BaseModel):
    items: list[TermListItemResponse]
    total: int
    failed_count: int
    ai_block: AiBlock | None


class OccurrenceResponse(BaseModel):
    id: uuid.UUID
    original_text: str
    context_sentence: str | None
    source_url: str | None
    source_timestamp_seconds: int | None
    captured_at: datetime
    sense_index: int | None = Field(
        description="Posição do sentido em `payload.senses`, a partir de 0"
    )
    context_audio: AudioRefOut | None = Field(
        description="Só no detalhe do termo; nulo sem enriquecimento ou sem frase"
    )
    context_translation: str | None = Field(
        description=(
            "Tradução da frase de contexto; nula enquanto não houver ou se for igual à frase"
        )
    )
    source_text_pt: str | None = Field(
        description="Texto em português digitado na captura; nulo nas demais capturas"
    )
    source_distinction_pt: str | None = Field(
        description="Distinção da opção escolhida na captura em português"
    )


class TermDetailResponse(BaseModel):
    id: uuid.UUID
    language: Language
    text: str
    notes: str | None
    created_at: datetime
    occurrences: list[OccurrenceResponse]
    status: TermStatus
    ai_block: AiBlock | None = Field(
        description="Limite de IA que segura o termo; nulo fora da fila"
    )
    enrichment: EnrichmentResponse | None
    sentences: list[SentenceResponse]
    merge_proposal: MergeProposalResponse | None
    new_context_pending: bool
    spelling_corrected_from: str | None
    text_confirmed: bool
    review: CardReviewResponse | None = Field(description="Nulo quando o termo não tem cartão")
    audio: AudioRefOut | None = Field(description="Nulo quando o termo não tem enriquecimento")
    practice_rounds: list[TermPracticeOut] = Field(
        description="Rodadas da prática com o termo, da mais recente (até 20)"
    )


class TermUpdateRequest(BaseModel):
    """Só os campos presentes no corpo são alterados."""

    term: str | None = Field(default=None, max_length=_TEXT_FIELD_MAX)
    notes: str | None = Field(default=None, max_length=_TEXT_FIELD_MAX)


class OccurrenceUpdateRequest(BaseModel):
    """Substituição completa dos três campos editáveis."""

    context_sentence: str | None = Field(default=None, max_length=_TEXT_FIELD_MAX)
    source_url: str | None = Field(default=None, max_length=_TEXT_FIELD_MAX)
    source_timestamp: str | None = Field(default=None, max_length=_TEXT_FIELD_MAX)
