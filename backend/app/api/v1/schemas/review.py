import uuid
from typing import Annotated, Literal, Self

from pydantic import BaseModel, Field, model_validator

from app.api.v1.schemas.audio import AudioRefOut
from app.domain.enrichment_schema import SpeechLevel
from app.domain.exercises import GAP_ANSWER_MAX, GAP_PARTS_MAX, GAP_PARTS_MIN, GapResult
from app.domain.languages import Language
from app.domain.review import ExerciseType, FrontKind, Mastery, Rating


class DayGoalSchema(BaseModel):
    """Cartões distintos da fila do dia, sem os extras; igual com e sem `extend` (RN-005)."""

    done: int
    total: int
    remaining: int
    beyond: int = Field(description='Extras ainda disponíveis em "Continuar revisando"')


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
    goal: DayGoalSchema
    answers_today: int
    correct_today: int = Field(description="Respostas de hoje com nota diferente de `again`")


class SpeechFormsBrief(BaseModel):
    informal: str
    polite: str
    formal: str


class ReviewTermRef(BaseModel):
    id: uuid.UUID
    text: str
    language: Language
    pronunciation: str | None
    speech_level: SpeechLevel | None
    speech_forms: SpeechFormsBrief | None
    audio: AudioRefOut


class CardFront(BaseModel):
    text: str
    # `[start, end)` em code points (Python); o cliente confere o trecho antes de marcar.
    highlight: tuple[int, int] | None
    kind: FrontKind
    audio: AudioRefOut


class SenseExample(BaseModel):
    text: str
    translation_pt: str | None
    audio: AudioRefOut


class BackSense(BaseModel):
    index: int
    part_of_speech: str
    definition: str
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


class RecognitionExercise(BaseModel):
    type: Literal["recognition"]
    term: ReviewTermRef
    front: CardFront | None
    back: CardBack


class MultipleChoiceExercise(BaseModel):
    """Sem o índice certo nem o verso: a resposta só sai no `reveal`."""

    type: Literal["multiple_choice"]
    term: ReviewTermRef
    front: CardFront | None
    options: list[str] = Field(min_length=4, max_length=4)


class ListeningExercise(BaseModel):
    """Só o áudio da frase: nem termo, nem texto, nem verso."""

    type: Literal["listening"]
    front_audio: AudioRefOut


class GapSegment(BaseModel):
    """Trecho fixo (`text`) ou lacuna de índice `blank`; exatamente um dos dois."""

    text: str | None
    blank: int | None

    @model_validator(mode="after")
    def _one_of(self) -> Self:
        if (self.text is None) == (self.blank is None):
            raise ValueError("exactly one of text or blank")
        return self


class GapExercise(BaseModel):
    type: Literal["gap"]
    gap_sentence_id: uuid.UUID
    segments: list[GapSegment]
    blank_count: int
    translation_pt: str
    translation_highlight: tuple[int, int] | None


Exercise = Annotated[
    RecognitionExercise | MultipleChoiceExercise | ListeningExercise | GapExercise,
    Field(discriminator="type"),
]


class ReviewCard(BaseModel):
    card_id: uuid.UUID
    version: int
    leech: LeechInfo | None
    intervals: GradeIntervals
    exercise: Exercise


class ReviewSessionResponse(BaseModel):
    summary: SessionSummarySchema
    card: ReviewCard | None
    upcoming_audio: list[AudioRefOut] = Field(
        description="Áudios prontos do termo e da frente do próximo cartão provável"
    )


GapParts = Annotated[
    list[Annotated[str, Field(max_length=GAP_ANSWER_MAX)]],
    Field(min_length=GAP_PARTS_MIN, max_length=GAP_PARTS_MAX),
]


class ExerciseGrade(BaseModel):
    """O que o cliente apresentou e respondeu; o servidor recalcula a nota sugerida (D13)."""

    presented: ExerciseType
    switched: bool = False
    choice_index: int | None = Field(default=None, ge=0, le=3)
    gap_sentence_id: uuid.UUID | None = None
    parts: GapParts | None = None
    hint_used: bool = False

    @model_validator(mode="after")
    def _fields_match_presented(self) -> Self:
        if self.presented == ExerciseType.RECOGNITION and self.switched:
            raise ValueError("recognition cannot be switched")
        if self.presented != ExerciseType.MULTIPLE_CHOICE and self.choice_index is not None:
            raise ValueError("choice_index is only for multiple_choice")
        is_gap = self.presented == ExerciseType.GAP
        if not is_gap and (self.gap_sentence_id or self.parts is not None or self.hint_used):
            raise ValueError("gap_sentence_id, parts and hint_used are only for gap")
        return self


class GradeRequest(BaseModel):
    rating: Rating
    duration_ms: int = Field(ge=0, description="Tempo entre a frente aparecer e a nota")
    version: int = Field(ge=1, description="Versão do cartão apresentado")
    extend: bool = False
    exercise: ExerciseGrade | None = None


class RevealChoiceRequest(BaseModel):
    kind: Literal["choice"]
    version: int = Field(ge=1)
    choice_index: int = Field(ge=0, le=3)


class RevealGapRequest(BaseModel):
    kind: Literal["gap"]
    version: int = Field(ge=1)
    gap_sentence_id: uuid.UUID
    parts: GapParts
    hint_used: bool = False


class RevealListeningRequest(BaseModel):
    kind: Literal["listening"]
    version: int = Field(ge=1)


class RevealSwitchRequest(BaseModel):
    kind: Literal["switch"]
    version: int = Field(ge=1)


RevealRequest = Annotated[
    RevealChoiceRequest | RevealGapRequest | RevealListeningRequest | RevealSwitchRequest,
    Field(discriminator="kind"),
]


class ExerciseRevealResponse(BaseModel):
    term: ReviewTermRef
    front: CardFront | None
    back: CardBack
    correct_index: int | None
    result: GapResult | None
    expected_parts: list[str] | None
    suggested_rating: Rating | None
    gap_audio: AudioRefOut | None


class HintRequest(BaseModel):
    version: int = Field(ge=1)
    gap_sentence_id: uuid.UUID


class HintResponse(BaseModel):
    hints: list[str]


class GradeResponse(BaseModel):
    review_id: uuid.UUID
    session: ReviewSessionResponse


class UndoRequest(BaseModel):
    extend: bool = False


class CardUpdateRequest(BaseModel):
    suspended: bool


class CardReviewResponse(BaseModel):
    card_id: uuid.UUID
    version: int
    mastery: Mastery
    strength: int
    suspended: bool
    lapses: int
    due_in_days: int | None = Field(
        description="Dias até a próxima revisão (negativo = atrasado); nulo se nunca revisado"
    )


class TermReviewBadge(BaseModel):
    mastery: Mastery
    strength: int
    suspended: bool
    due_in_days: int | None = Field(
        description="Dias até a próxima revisão (negativo = atrasado); nulo se nunca revisado"
    )
