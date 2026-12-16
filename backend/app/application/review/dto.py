"""Visões da revisão devolvidas pela camada de aplicação."""

import uuid
from dataclasses import dataclass

from app.application.audio.lookup import AudioRef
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
class ReviewCardView:
    card_id: uuid.UUID
    version: int
    term: TermRefView
    # `None`: a frente mostra só o termo.
    front: FrontView | None
    back: BackView
    leech: LeechView | None
    intervals: IntervalsView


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


@dataclass(frozen=True)
class CardReviewView:
    """Bloco "Revisão" do detalhe do termo (RF-016)."""

    card_id: uuid.UUID
    version: int
    mastery: Mastery
    strength: int
    suspended: bool
    lapses: int
    # Dias de Brasília até o vencimento (negativo = atrasado); `None` para cartão novo.
    due_in_days: int | None
