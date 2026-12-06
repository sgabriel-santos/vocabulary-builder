import uuid

from pydantic import BaseModel

from app.domain.review import FrontKind


class SessionSummarySchema(BaseModel):
    total: int
    reviews: int
    new: int
    beyond_limit: int
    done_reviews: int
    done_new: int
    tomorrow_reviews: int
    tomorrow_new: int
    has_any_card: bool


class ReviewTermRef(BaseModel):
    id: uuid.UUID
    text: str
    ipa: str | None


class CardFront(BaseModel):
    text: str
    # `[start, end)` em code points (Python); o cliente confere o trecho antes de marcar.
    highlight: tuple[int, int] | None
    kind: FrontKind


class SenseExample(BaseModel):
    text: str
    translation_pt: str | None


class BackSense(BaseModel):
    index: int
    part_of_speech: str
    definition_en: str
    translation_pt: str
    example: SenseExample | None


class CardBack(BaseModel):
    highlighted_sense: int | None
    sentence_translation: str | None
    reprocess_hint: bool
    senses: list[BackSense]


class LeechInfo(BaseModel):
    lapses: int


class GradeIntervals(BaseModel):
    """Segundos até o próximo vencimento para cada nota."""

    again: int
    hard: int
    good: int
    easy: int


class ReviewCard(BaseModel):
    card_id: uuid.UUID
    version: int
    term: ReviewTermRef
    front: CardFront | None
    back: CardBack
    leech: LeechInfo | None
    intervals: GradeIntervals


class ReviewSessionResponse(BaseModel):
    summary: SessionSummarySchema
    card: ReviewCard | None
