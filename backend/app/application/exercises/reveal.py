"""`reveal` e dica do exercício: corrigem e mostram o verso sem gravar nada (§4.2, §4.3, §6.10)."""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Card, GapSentence
from app.application.audio.lookup import AudioRef, audio_refs
from app.application.exercises.errors import ExerciseStale
from app.application.exercises.view import CurrentExercise
from app.application.review.cards import card_state, load_owned_card
from app.application.review.dto import RecognitionExerciseView
from app.application.review.errors import CardStale
from app.application.review.session import CardParts, card_parts, exercise_for, recognition_view
from app.domain.audio import AudioConfig, voice_for
from app.domain.exercises import (
    GAP_PARTS_MAX,
    GAP_PARTS_MIN,
    ExerciseConfig,
    GapResult,
    check_gap,
    expected_display,
    hint_mask,
    in_steps,
    suggest_choice,
)
from app.domain.review import (
    BackLayout,
    ExerciseType,
    Phase,
    Rating,
    ReviewErrorCode,
    ReviewInputError,
    back_layout,
)


@dataclass(frozen=True)
class RevealChoice:
    choice_index: int


@dataclass(frozen=True)
class RevealGap:
    gap_sentence_id: uuid.UUID
    parts: Sequence[str]
    hint_used: bool


@dataclass(frozen=True)
class RevealListening:
    pass


@dataclass(frozen=True)
class RevealSwitch:
    pass


RevealKind = RevealChoice | RevealGap | RevealListening | RevealSwitch


@dataclass(frozen=True)
class RevealView:
    recognition: RecognitionExerciseView
    correct_index: int | None = None
    result: GapResult | None = None
    expected_parts: tuple[str, ...] | None = None
    suggested_rating: Rating | None = None
    gap_audio: AudioRef | None = None


@dataclass(frozen=True)
class _Resolved:
    card: Card
    card_parts: CardParts
    exercise: CurrentExercise
    steps: bool


async def _resolve(
    db: AsyncSession,
    user_id: uuid.UUID,
    card_id: uuid.UUID,
    version: int,
    *,
    audio_config: AudioConfig,
    exercise_config: ExerciseConfig,
) -> _Resolved:
    card = await load_owned_card(db, user_id, card_id)
    if card.version != version or card.suspended:
        raise CardStale
    parts = await card_parts(db, card)
    exercise = await exercise_for(db, card, parts, exercise_config, audio_config)
    state = card_state(card)
    return _Resolved(card, parts, exercise, in_steps(state.reps, Phase(state.scheduling.phase)))


def _gap_of(exercise: CurrentExercise, gap_sentence_id: uuid.UUID) -> GapSentence:
    if exercise.type != ExerciseType.GAP or exercise.gap is None:
        raise ExerciseStale
    if exercise.gap.id != gap_sentence_id:
        raise ExerciseStale
    return exercise.gap


def _spans(gap: GapSentence) -> list[tuple[int, int]]:
    return [(int(a), int(b)) for a, b in gap.parts or []]


async def reveal_exercise(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    card_id: uuid.UUID,
    version: int,
    request: RevealKind,
    audio_config: AudioConfig,
    exercise_config: ExerciseConfig,
) -> RevealView:
    resolved = await _resolve(
        db,
        user_id,
        card_id,
        version,
        audio_config=audio_config,
        exercise_config=exercise_config,
    )
    card, parts, exercise = resolved.card, resolved.card_parts, resolved.exercise

    match request:
        case RevealChoice(choice_index):
            if exercise.type != ExerciseType.MULTIPLE_CHOICE or exercise.correct_index is None:
                raise ExerciseStale
            correct = exercise.correct_index
            return RevealView(
                recognition=await recognition_view(db, card, parts, audio_config),
                correct_index=correct,
                suggested_rating=suggest_choice(choice_index == correct, resolved.steps),
            )
        case RevealListening() | RevealSwitch():
            allowed = (
                {ExerciseType.LISTENING}
                if isinstance(request, RevealListening)
                else {ExerciseType.MULTIPLE_CHOICE, ExerciseType.LISTENING, ExerciseType.GAP}
            )
            if exercise.type not in allowed:
                raise ExerciseStale
            return RevealView(recognition=await recognition_view(db, card, parts, audio_config))
        case RevealGap(gap_sentence_id, answer, hint_used):
            gap = _gap_of(exercise, gap_sentence_id)
            spans = _spans(gap)
            if not GAP_PARTS_MIN <= len(answer) <= GAP_PARTS_MAX or len(answer) != len(spans):
                raise ReviewInputError(ReviewErrorCode.INVALID_GAP_PARTS, "parts")
            text = gap.text or ""
            expected = expected_display(text, spans)
            payload = parts.content.payload
            others = {
                *(gap.other_forms or []),
                payload.get("canonical_form") or "",
                *(payload.get("inflections") or []),
                parts.content.term.text,
            }
            check = check_gap(
                expected,
                {o for o in others if o},
                answer,
                hint_used=hint_used,
                steps=resolved.steps,
                language=parts.language,
            )
            layout = _gap_layout(parts, gap)
            voice = voice_for(audio_config, parts.language)
            refs = await audio_refs(db, user_id=user_id, voice=voice, texts=[text])
            recognition = await recognition_view(db, card, parts, audio_config, layout)
            return RevealView(
                recognition=_without_front(recognition),
                result=check.result,
                expected_parts=tuple(expected),
                suggested_rating=check.suggested,
                gap_audio=refs.get(text),
            )


def _gap_layout(parts: CardParts, gap: GapSentence) -> BackLayout:
    return back_layout(parts.senses, None, parts.content.ai_sentences, gap.sense_index)


def _without_front(view: RecognitionExerciseView) -> RecognitionExerciseView:
    return RecognitionExerciseView(term=view.term, front=None, back=view.back)


async def gap_hint(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    card_id: uuid.UUID,
    version: int,
    gap_sentence_id: uuid.UUID,
    audio_config: AudioConfig,
    exercise_config: ExerciseConfig,
) -> list[str]:
    resolved = await _resolve(
        db,
        user_id,
        card_id,
        version,
        audio_config=audio_config,
        exercise_config=exercise_config,
    )
    gap = _gap_of(resolved.exercise, gap_sentence_id)
    expected = expected_display(gap.text or "", _spans(gap))
    return [hint_mask(p, resolved.card_parts.language) for p in expected]
