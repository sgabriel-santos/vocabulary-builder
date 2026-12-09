"""Visões da prática devolvidas pela camada de aplicação."""

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from app.application.audio.lookup import AudioRef
from app.domain.practice import Naturalness, SentenceEvaluation, TermVerdict


@dataclass(frozen=True)
class SenseView:
    part_of_speech: str
    definition_en: str
    translation_pt: str


@dataclass(frozen=True)
class DrawnTermView:
    id: uuid.UUID
    text: str
    senses: list[SenseView]


@dataclass(frozen=True)
class DrawView:
    terms: list[DrawnTermView]
    eligible_count: int


@dataclass(frozen=True)
class RoundTermView:
    position: int
    term_id: uuid.UUID | None
    text: str


@dataclass(frozen=True)
class TermAssessmentView:
    term: int
    term_text: str
    verdict: TermVerdict
    sense_used: str | None
    explanation_pt: str | None


@dataclass(frozen=True)
class CorrectionView:
    original: str
    corrected: str
    explanation_pt: str


@dataclass(frozen=True)
class EvaluationView:
    terms: list[TermAssessmentView]
    corrections: list[CorrectionView]
    suggested_text: str
    naturalness: Naturalness
    comment_pt: str


@dataclass(frozen=True)
class RecordingView:
    recording_id: uuid.UUID
    mime_type: str
    recorded_at: datetime


@dataclass(frozen=True)
class AttemptView:
    id: uuid.UUID
    created_at: datetime
    text: str
    evaluation: EvaluationView
    suggested_audio: AudioRef
    recording: RecordingView | None


@dataclass(frozen=True)
class SubmitResult:
    round_id: uuid.UUID
    attempt: AttemptView


@dataclass(frozen=True)
class LastAttemptView:
    text: str
    naturalness: Naturalness


@dataclass(frozen=True)
class RoundSummaryView:
    id: uuid.UUID
    created_at: datetime
    terms: list[RoundTermView]
    last_attempt: LastAttemptView
    attempt_count: int


@dataclass(frozen=True)
class RoundPage:
    items: list[RoundSummaryView]
    total: int


@dataclass(frozen=True)
class RoundDetailView:
    id: uuid.UUID
    created_at: datetime
    terms: list[RoundTermView]
    attempts: list[AttemptView]


@dataclass(frozen=True)
class TermPracticeView:
    round_id: uuid.UUID
    created_at: datetime
    last_text: str
    verdict: TermVerdict


def evaluation_view(payload: Mapping[str, Any], terms: Sequence[RoundTermView]) -> EvaluationView:
    """Avaliação gravada (JSON da §2.5) com o texto de cada termo vindo da rodada, não da IA."""
    evaluation = SentenceEvaluation.model_validate(payload)
    texts = {t.position: t.text for t in terms}
    return EvaluationView(
        terms=[
            TermAssessmentView(
                term=a.term,
                term_text=texts.get(a.term, ""),
                verdict=a.verdict,
                sense_used=a.sense_used,
                explanation_pt=a.explanation_pt,
            )
            for a in evaluation.terms
        ],
        corrections=[
            CorrectionView(c.original, c.corrected, c.explanation_pt)
            for c in evaluation.corrections
        ],
        suggested_text=evaluation.suggested_text,
        naturalness=evaluation.naturalness,
        comment_pt=evaluation.comment_pt,
    )
