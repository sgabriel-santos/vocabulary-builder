import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.api.v1.schemas.audio import AudioRefOut
from app.domain.practice import TERM_COUNT_MAX, TERM_COUNT_MIN, Naturalness, TermVerdict

# Limites só de segurança: os de negócio ficam em domain/practice.py.
_TEXT_SAFETY_MAX = 2_000
_TERM_IDS_SAFETY_MAX = 50


class DrawRequest(BaseModel):
    count: int = Field(ge=TERM_COUNT_MIN, le=TERM_COUNT_MAX)
    exclude_term_ids: list[uuid.UUID] = Field(default_factory=list, max_length=TERM_COUNT_MAX)


class SenseOut(BaseModel):
    part_of_speech: str
    definition_en: str
    translation_pt: str


class DrawnTermOut(BaseModel):
    id: uuid.UUID
    text: str
    senses: list[SenseOut]


class DrawOut(BaseModel):
    terms: list[DrawnTermOut]
    # Elegíveis no total (inclusive os excluídos do pedido): a tela decide "Trocar" e os avisos.
    eligible_count: int


class SubmitRequest(BaseModel):
    round_id: uuid.UUID | None = None
    # Sem limite de quantidade aqui: fora de 1..4 distintos vira `practice_request_invalid`.
    term_ids: list[uuid.UUID] | None = Field(default=None, max_length=_TERM_IDS_SAFETY_MAX)
    text: str = Field(max_length=_TEXT_SAFETY_MAX)


class TermAssessmentOut(BaseModel):
    term: int
    term_text: str = Field(description="Texto do termo na rodada (não vem da IA)")
    verdict: TermVerdict
    sense_used: str | None
    explanation_pt: str | None


class CorrectionOut(BaseModel):
    original: str
    corrected: str
    explanation_pt: str


class EvaluationOut(BaseModel):
    terms: list[TermAssessmentOut]
    corrections: list[CorrectionOut]
    suggested_text: str
    naturalness: Naturalness
    comment_pt: str


class RecordingOut(BaseModel):
    recording_id: uuid.UUID
    mime_type: str
    recorded_at: datetime


class AttemptOut(BaseModel):
    id: uuid.UUID
    created_at: datetime
    text: str
    evaluation: EvaluationOut
    suggested_audio: AudioRefOut
    recording: RecordingOut | None


class SubmitOut(BaseModel):
    round_id: uuid.UUID
    attempt: AttemptOut


class RoundTermOut(BaseModel):
    position: int
    term_id: uuid.UUID | None = Field(description="Nulo quando o termo foi excluído (RN-014)")
    text: str = Field(description="Texto do termo no sorteio")


class LastAttemptOut(BaseModel):
    text: str
    naturalness: Naturalness


class RoundSummaryOut(BaseModel):
    id: uuid.UUID
    created_at: datetime
    terms: list[RoundTermOut]
    last_attempt: LastAttemptOut
    attempt_count: int


class RoundPageOut(BaseModel):
    items: list[RoundSummaryOut]
    total: int


class RoundDetailOut(BaseModel):
    id: uuid.UUID
    created_at: datetime
    terms: list[RoundTermOut]
    attempts: list[AttemptOut] = Field(description="Em ordem de envio")


class TermPracticeOut(BaseModel):
    round_id: uuid.UUID
    created_at: datetime
    last_text: str
    verdict: TermVerdict = Field(description="Veredito do termo na última tentativa da rodada")
