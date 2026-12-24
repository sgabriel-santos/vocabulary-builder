"""Exercício atual do cartão: degrau, disponibilidade do material e resposta certa (§6.1, §6.10)."""

from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Card, GapSentence, ReviewLog, Term, TermDistractors
from app.application.audio.lookup import audio_refs
from app.domain.audio import AudioConfig, AudioUiStatus, voice_for
from app.domain.exercises import (
    DISTRACTOR_COUNT,
    OPTION_COUNT,
    Availability,
    ExerciseConfig,
    MaterialStatus,
    choose_exercise,
    correct_option,
    normalize_answer,
    short_translation,
    shuffled_options,
    tier,
)
from app.domain.languages import Language
from app.domain.review import ExerciseType, SenseContent


@dataclass(frozen=True)
class CurrentExercise:
    type: ExerciseType
    # Só no servidor: o índice certo nunca vai para o payload da sessão (D5).
    options: tuple[str, ...] = ()
    correct_index: int | None = None
    gap: GapSentence | None = None


async def current_exercise(
    db: AsyncSession,
    card: Card,
    *,
    term: Term,
    senses: Sequence[SenseContent],
    highlighted: int | None,
    front_text: str | None,
    config: ExerciseConfig,
    audio_config: AudioConfig,
    seed: str,
) -> CurrentExercise:
    """Determinístico pelo estado do cartão, pelo último log e pelo material (§5.3)."""
    level = tier(card.reps, card.stability, config)
    language = Language(term.language)
    last = None
    if level == 2:
        last_type = await db.scalar(
            select(ReviewLog.exercise_type)
            .where(ReviewLog.card_id == card.id)
            .order_by(ReviewLog.reviewed_at.desc(), ReviewLog.id.desc())
            .limit(1)
        )
        last = ExerciseType(last_type) if last_type is not None else None

    options: list[str] = []
    correct_index: int | None = None
    if level == 1:
        material = await mc_material(db, term, senses=senses, highlighted=highlighted, seed=seed)
        if material is not None:
            options, correct_index = material

    voice = voice_for(audio_config, language)
    listening = False
    if level == 2 and front_text is not None:
        refs = await audio_refs(db, user_id=card.user_id, voice=voice, texts=[front_text])
        ref = refs.get(front_text)
        listening = ref is not None and ref.status == AudioUiStatus.READY

    gap: GapSentence | None = None
    if level == 3:
        gap = await _presentable_gap(db, card, term, voice)

    exercise = choose_exercise(
        level,
        last,
        Availability(distractors=bool(options), listening=listening, gap=gap is not None),
    )
    return CurrentExercise(
        type=exercise,
        options=tuple(options) if exercise == ExerciseType.MULTIPLE_CHOICE else (),
        correct_index=correct_index if exercise == ExerciseType.MULTIPLE_CHOICE else None,
        gap=gap if exercise == ExerciseType.GAP else None,
    )


async def mc_material(
    db: AsyncSession,
    term: Term,
    *,
    senses: Sequence[SenseContent],
    highlighted: int | None,
    seed: str,
) -> tuple[list[str], int] | None:
    """Opções embaralhadas e índice certo; `None` se os distratores não valem mais (RN-004)."""
    if not senses:
        return None
    distractors = await db.scalar(
        select(TermDistractors.options).where(
            TermDistractors.term_id == term.id,
            TermDistractors.status == MaterialStatus.READY.value,
            TermDistractors.enrichment_revision == term.enrichment_revision,
        )
    )
    if distractors is None or len(distractors) != DISTRACTOR_COUNT:
        return None
    language = Language(term.language)
    correct = correct_option(senses, highlighted)
    wrong = [short_translation(d) for d in distractors]
    if len({normalize_answer(o, language) for o in (correct, *wrong)}) != OPTION_COUNT:
        return None
    return shuffled_options(correct, wrong, seed)


async def _presentable_gap(
    db: AsyncSession, card: Card, term: Term, voice: str | None
) -> GapSentence | None:
    """A mais antiga não usada, vigente e com áudio pronto; sem áudio, tenta a seguinte (RN-003)."""
    rows = list(
        await db.scalars(
            select(GapSentence)
            .where(
                GapSentence.card_id == card.id,
                GapSentence.status == MaterialStatus.READY.value,
                GapSentence.used_at.is_(None),
                GapSentence.enrichment_revision == term.enrichment_revision,
                GapSentence.text.is_not(None),
                GapSentence.parts.is_not(None),
            )
            .order_by(GapSentence.created_at, GapSentence.id)
        )
    )
    if not rows:
        return None
    refs = await audio_refs(
        db, user_id=card.user_id, voice=voice, texts=[g.text for g in rows if g.text]
    )
    for row in rows:
        ref = refs.get(row.text or "")
        if ref is not None and ref.status == AudioUiStatus.READY:
            return row
    return None
