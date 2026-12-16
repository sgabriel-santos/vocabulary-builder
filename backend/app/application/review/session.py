"""Sessão de revisão recalculada a cada resposta (RF-004 a RF-006, RF-010 a RF-012).

Sem estado no servidor: candidatos e contadores do dia vêm do banco, o domínio escolhe o
próximo cartão e esta camada monta a frente, o verso e a prévia dos intervalos.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import (
    Card,
    ExampleSentence,
    Occurrence,
    ReviewLog,
    Term,
    TermEnrichment,
)
from app.application.audio.lookup import AudioRef, audio_refs
from app.application.languages.profile import language_settings
from app.application.review.cards import card_mastery, card_state, schedule_seed
from app.application.review.dto import (
    BackView,
    ExampleView,
    FrontView,
    IntervalsView,
    LeechView,
    ReviewCardView,
    ReviewSessionView,
    SenseView,
    SpeechFormsBriefView,
    TermRefView,
)
from app.application.review.settings import get_review_settings
from app.domain.audio import AudioConfig, AudioUiStatus, ui_status, voice_for
from app.domain.enrichment import CefrLevel, Frequency, SentenceOrigin, day_start_utc
from app.domain.enrichment_schema import pronunciation
from app.domain.languages import Language, displayed_definition
from app.domain.review import (
    AiSentenceSource,
    CardCandidate,
    DayCounters,
    FrontChoice,
    Mastery,
    OccurrenceSource,
    Phase,
    Rating,
    ReviewSettings,
    SenseContent,
    back_layout,
    find_highlight,
    plan_session,
    select_front,
)
from app.domain.terms import TermStatus
from app.ports.scheduler import Scheduler


def _speech_forms_brief(payload: dict[str, Any]) -> SpeechFormsBriefView | None:
    """Payloads anteriores ao prompt v4 não têm `speech_forms` (FRD §12)."""
    forms = payload.get("speech_forms")
    if not isinstance(forms, dict):
        return None
    informal, polite, formal = (forms.get(k) for k in ("informal", "polite", "formal"))
    if not (isinstance(informal, str) and isinstance(polite, str) and isinstance(formal, str)):
        return None
    return SpeechFormsBriefView(informal, polite, formal)


async def get_session(
    db: AsyncSession,
    scheduler: Scheduler,
    now: datetime,
    *,
    user_id: uuid.UUID,
    language: Language,
    audio_config: AudioConfig,
    extend: bool = False,
    force_card_id: uuid.UUID | None = None,
) -> ReviewSessionView:
    """`force_card_id`: cartão a mostrar no lugar do escolhido (desfazer), se for candidato."""
    settings = await get_review_settings(db, user_id, language)
    cards = await _candidates(db, user_id, language)
    counters = await day_counters(db, user_id, now, language)
    plan = plan_session(
        [candidate for _, candidate in cards.values()], counters, settings, now, extend=extend
    )
    next_id = force_card_id if force_card_id in cards else plan.next_card_id
    # Com o cartão forçado, o escolhido pelo plano é o provável seguinte.
    upcoming_id = plan.upcoming_card_id if next_id == plan.next_card_id else plan.next_card_id
    card_view = None
    if next_id is not None:
        card_view = await build_card_view(
            db, scheduler, cards[next_id][0], settings, now, audio_config=audio_config
        )
    upcoming_audio: tuple[AudioRef, ...] = ()
    if upcoming_id is not None:
        upcoming_audio = await _upcoming_audio(db, cards[upcoming_id][0], audio_config)
    return ReviewSessionView(summary=plan.summary, card=card_view, upcoming_audio=upcoming_audio)


async def _upcoming_audio(
    db: AsyncSession, card: Card, audio_config: AudioConfig
) -> tuple[AudioRef, ...]:
    """RF-009: só o termo e a frase da frente, os primeiros a tocar no cartão seguinte."""
    content = await load_card_content(db, card)
    texts = [content.term.text]
    if content.choice is not None:
        texts.append(content.choice.text)
    voice = voice_for(audio_config, Language(content.term.language))
    refs = await audio_refs(db, user_id=card.user_id, voice=voice, texts=texts)
    ready = (refs.get(t) for t in texts)
    return tuple(r for r in ready if r is not None and r.status == AudioUiStatus.READY)


async def _candidates(
    db: AsyncSession, user_id: uuid.UUID, language: Language
) -> dict[uuid.UUID, tuple[Card, CardCandidate]]:
    """§5.3: não suspenso, termo com enriquecimento vigente e diferente de `unrecognized`."""
    rows = await db.execute(
        select(
            Card,
            TermEnrichment.payload["frequency"].astext,
            TermEnrichment.payload["cefr_level"].astext,
        )
        .join(Term, Term.id == Card.term_id)
        .join(TermEnrichment, TermEnrichment.term_id == Card.term_id)
        .where(
            Card.user_id == user_id,
            Card.suspended.is_(False),
            Term.status != TermStatus.UNRECOGNIZED,
            Term.language == language,
        )
    )
    result: dict[uuid.UUID, tuple[Card, CardCandidate]] = {}
    for card, frequency, cefr in rows:
        result[card.id] = (
            card,
            CardCandidate(
                id=card.id,
                phase=Phase(card.phase),
                reps=card.reps,
                due_at=card.due_at,
                last_review_at=card.last_review_at,
                term_ready_at=card.term_ready_at,
                frequency=_enum_or_none(Frequency, frequency),
                cefr_level=_enum_or_none(CefrLevel, cefr),
            ),
        )
    return result


def _enum_or_none[E: (Frequency, CefrLevel)](enum: type[E], value: str | None) -> E | None:
    try:
        return enum(value) if value is not None else None
    except ValueError:
        return None


async def day_counters(
    db: AsyncSession, user_id: uuid.UUID, now: datetime, language: Language
) -> DayCounters:
    """RN-007: cartão apresentado novo hoje conta só nos novos, inclusive nas notas seguintes."""
    today = (
        ReviewLog.user_id == user_id,
        ReviewLog.reviewed_at >= day_start_utc(now),
        ReviewLog.card_id.in_(
            select(Card.id).join(Term, Term.id == Card.term_id).where(Term.language == language)
        ),
    )
    new_today = select(ReviewLog.card_id).where(*today, ReviewLog.was_new)
    new_done = await db.scalar(select(func.count()).select_from(new_today.subquery()))
    reviews_done = await db.scalar(
        select(func.count(func.distinct(ReviewLog.card_id))).where(
            *today, ReviewLog.was_new.is_(False), ReviewLog.card_id.not_in(new_today)
        )
    )
    return DayCounters(new_done=new_done or 0, reviews_done=reviews_done or 0)


@dataclass(frozen=True)
class CardContent:
    """Conteúdo vigente do termo do cartão e a frente escolhida pelo rodízio (RN-001, RN-003)."""

    term: Term
    payload: dict[str, Any]
    choice: FrontChoice | None
    ai_sentences: list[AiSentenceSource]


async def load_card_content(db: AsyncSession, card: Card) -> CardContent:
    term, payload = (
        await db.execute(
            select(Term, TermEnrichment.payload)
            .outerjoin(TermEnrichment, TermEnrichment.term_id == Term.id)
            .where(Term.id == card.term_id)
        )
    ).one()
    payload = payload or {}
    occurrences = [
        OccurrenceSource(o.id, o.context_sentence, o.captured_at, o.sense_index, o.original_text)
        for o in await db.scalars(select(Occurrence).where(Occurrence.term_id == term.id))
    ]
    ai_sentences = [
        AiSentenceSource(
            s.id, s.text, s.translation_pt, s.sense_index, s.position or 0, s.used_form
        )
        for s in await db.scalars(
            select(ExampleSentence).where(
                ExampleSentence.term_id == term.id,
                ExampleSentence.origin == SentenceOrigin.AI_GENERATED,
            )
        )
    ]
    ai_forms = [payload.get("canonical_form") or "", *(payload.get("inflections") or []), term.text]
    choice = select_front(card.front_cursor, occurrences, ai_sentences, ai_forms)
    return CardContent(term, payload, choice, ai_sentences)


async def build_card_view(
    db: AsyncSession,
    scheduler: Scheduler,
    card: Card,
    settings: ReviewSettings,
    now: datetime,
    *,
    audio_config: AudioConfig,
) -> ReviewCardView:
    """Conteúdo vigente do termo (RN-003) com a prévia dos quatro botões (RF-007)."""
    content = await load_card_content(db, card)
    term, payload, choice = content.term, content.payload, content.choice
    language = Language(term.language)
    level = (await language_settings(db, card.user_id, language)).cefr_level
    layout = back_layout(_senses(payload, level), choice, content.ai_sentences)
    texts = [term.text, *(s.example.text for s in layout.senses if s.example is not None)]
    if choice is not None:
        texts.append(choice.text)
    voice = voice_for(audio_config, language)
    refs = await audio_refs(db, user_id=card.user_id, voice=voice, texts=texts)

    def audio(text: str) -> AudioRef:
        return refs.get(text) or AudioRef(ui_status(None), None)

    return ReviewCardView(
        card_id=card.id,
        version=card.version,
        term=TermRefView(
            term.id,
            term.text,
            language,
            pronunciation(payload, language),
            payload.get("speech_level") or None,
            _speech_forms_brief(payload),
            audio(term.text),
        ),
        front=None
        if choice is None
        else FrontView(
            choice.text,
            find_highlight(choice.text, choice.forms, exact=choice.exact),
            choice.kind,
            audio(choice.text),
        ),
        back=BackView(
            highlighted_sense=layout.highlighted_sense,
            sentence_translation=layout.sentence_translation,
            reprocess_hint=layout.reprocess_hint,
            senses=tuple(
                SenseView(
                    index=s.index,
                    part_of_speech=s.content.part_of_speech,
                    definition=s.content.definition,
                    translation_pt=s.content.translation_pt,
                    example=None
                    if s.example is None
                    else ExampleView(
                        s.example.text, s.example.translation_pt, audio(s.example.text)
                    ),
                )
                for s in layout.senses
            ),
        ),
        leech=LeechView(card.lapses) if card_mastery(card, settings) == Mastery.LEECH else None,
        intervals=_intervals(scheduler, card, settings, now),
    )


def _senses(payload: dict[str, Any], level: CefrLevel) -> Sequence[SenseContent]:
    return [
        SenseContent(s["part_of_speech"], displayed_definition(s, level), s["translation_pt"])
        for s in payload.get("senses") or []
    ]


def _intervals(
    scheduler: Scheduler, card: Card, settings: ReviewSettings, now: datetime
) -> IntervalsView:
    state = card_state(card).scheduling
    seconds = {
        rating: int(
            (
                scheduler.review(
                    state,
                    rating,
                    now,
                    desired_retention=float(settings.desired_retention),
                    seed=schedule_seed(card),
                ).due_at
                - now
            ).total_seconds()
        )
        for rating in Rating
    }
    return IntervalsView(
        again=seconds[Rating.AGAIN],
        hard=seconds[Rating.HARD],
        good=seconds[Rating.GOOD],
        easy=seconds[Rating.EASY],
    )
