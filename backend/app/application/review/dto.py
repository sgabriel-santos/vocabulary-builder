"""Visões da revisão devolvidas pela camada de aplicação."""

import uuid
from dataclasses import dataclass
from typing import Literal

from app.application.audio.lookup import AudioRef
from app.domain.exercises import Segment
from app.domain.review import FrontKind, Mastery, SessionSummary


@dataclass(frozen=True)
class SpeechFormsBriefView:
    informal: str
    polite: str
    formal: str


@dataclass(frozen=True)
class TermRefView:
    id: uuid.UUID
    text: str
    language: str
    pronunciation: str | None
    speech_level: str | None
    speech_forms: SpeechFormsBriefView | None
    audio: AudioRef


@dataclass(frozen=True)
class FrontView:
    text: str
    # `[start, end)` em code points; `None` quando nenhuma forma foi encontrada.
    highlight: tuple[int, int] | None
    kind: FrontKind
    audio: AudioRef


@dataclass(frozen=True)
class ExampleView:
    text: str
    translation_pt: str | None
    audio: AudioRef


@dataclass(frozen=True)
class SenseView:
    index: int
    part_of_speech: str
    definition: str
    translation_pt: str
    example: ExampleView | None


@dataclass(frozen=True)
class BackView:
    highlighted_sense: int | None
    sentence_translation: str | None
    reprocess_hint: bool
    senses: tuple[SenseView, ...]


@dataclass(frozen=True)
class LeechView:
    lapses: int


@dataclass(frozen=True)
class IntervalsView:
    """Segundos até o próximo vencimento para cada nota (RF-007)."""

    again: int
    hard: int
    good: int
    easy: int


@dataclass(frozen=True)
class RecognitionExerciseView:
    term: TermRefView
    # `None`: a frente mostra só o termo.
    front: FrontView | None
    back: BackView
    type: Literal["recognition"] = "recognition"


@dataclass(frozen=True)
class MultipleChoiceExerciseView:
    """Sem o índice certo nem o verso: a resposta só sai no `reveal` (D5)."""

    term: TermRefView
    front: FrontView | None
    options: tuple[str, ...]
    type: Literal["multiple_choice"] = "multiple_choice"


@dataclass(frozen=True)
class ListeningExerciseView:
    front_audio: AudioRef
    type: Literal["listening"] = "listening"


@dataclass(frozen=True)
class GapExerciseView:
    gap_sentence_id: uuid.UUID
    segments: tuple[Segment, ...]
    blank_count: int
    translation_pt: str
    translation_highlight: tuple[int, int] | None
    type: Literal["gap"] = "gap"


ExerciseView = (
    RecognitionExerciseView | MultipleChoiceExerciseView | ListeningExerciseView | GapExerciseView
)


@dataclass(frozen=True)
class ReviewCardView:
    card_id: uuid.UUID
    version: int
    leech: LeechView | None
    intervals: IntervalsView
    exercise: ExerciseView


@dataclass(frozen=True)
class ReviewSessionView:
    summary: SessionSummary
    card: ReviewCardView | None
    # Áudios prontos do termo e da frente do próximo cartão provável (RF-009).
    upcoming_audio: tuple[AudioRef, ...]


@dataclass(frozen=True)
class CardBadgeView:
    """Rótulo e barras de um termo na lista (RF-013)."""

    mastery: Mastery
    strength: int
    suspended: bool
    due_in_days: int | None


@dataclass(frozen=True)
class CardReviewView:
    """Bloco "Revisão" do detalhe do termo (RF-016)."""

    card_id: uuid.UUID
    version: int
    mastery: Mastery
    strength: int
    suspended: bool
    lapses: int
    # Dias no fuso da conta até o vencimento (negativo = atrasado); `None` para cartão novo.
    due_in_days: int | None
