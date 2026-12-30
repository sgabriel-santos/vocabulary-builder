"""Montagem de cenários via ORM, sem passar pelos casos de uso."""

import uuid
from collections.abc import AsyncGenerator, Sequence
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import (
    AudioClip,
    Card,
    GapSentence,
    GoogleFlow,
    Invite,
    Occurrence,
    OccurrenceTranslation,
    PracticeAttempt,
    PracticeRound,
    PracticeRoundTerm,
    ProviderCallLog,
    PushDevice,
    ReminderPreferences,
    ReminderSlot,
    ReviewLog,
    ServiceLimits,
    StudyDay,
    Term,
    TermDistractors,
    TermEnrichment,
    User,
    UserLanguage,
    UserSession,
    UserSettings,
)
from app.application.session import SessionFactory
from app.domain.audio import AudioStatus, normalize_audio_text, text_hash
from app.domain.auth import hash_token
from app.domain.enrichment import ProviderOperation
from app.domain.enrichment_schema import RESULT_MODELS, to_payload
from app.domain.exercises import ExerciseConfig, MaterialStatus
from app.domain.languages import Language
from app.domain.practice import SentenceEvaluation
from app.domain.reminders import DEFAULT_REMINDER_TIME, NoticeKind, Slot
from app.domain.review import ExerciseType, Phase, Rating, RatingSource
from app.domain.terms import TermOrigin, display_text, normalize_term
from app.domain.time_zones import DEFAULT_TIME_ZONE, local_date
from tests.fakes.llm import enrichment_response, korean_enrichment_response

DEFAULT_CREATED_AT = datetime(2025, 12, 1, 12, tzinfo=UTC)


def single_session_factory(db: AsyncSession) -> SessionFactory:
    """Fábrica para o worker que entrega sempre a sessão do teste (transação desfeita no fim)."""

    @asynccontextmanager
    async def session() -> AsyncGenerator[AsyncSession]:
        yield db

    return session


async def make_term(
    db: AsyncSession,
    user: User,
    text: str,
    *,
    notes: str | None = None,
    origin: TermOrigin = TermOrigin.MANUAL,
    language: Language = Language.EN,
    created_at: datetime = DEFAULT_CREATED_AT,
    occurrences: list[datetime] | int = 0,
    context_sentence: str | None = None,
    source_text_pt: str | None = None,
    source_distinction_pt: str | None = None,
) -> Term:
    """Cria um termo; `occurrences` é a quantidade ou a lista de `captured_at`."""
    term = Term(
        user_id=user.id,
        language=language.value,
        text=display_text(text),
        normalized_text=normalize_term(text),
        notes=notes,
        origin=origin,
        created_at=created_at,
        updated_at=created_at,
    )
    db.add(term)
    await db.flush()
    captured = [created_at] * occurrences if isinstance(occurrences, int) else occurrences
    db.add_all(
        Occurrence(
            term_id=term.id,
            original_text=text.strip(),
            context_sentence=context_sentence,
            captured_at=at,
            source_text_pt=source_text_pt,
            source_distinction_pt=source_distinction_pt,
        )
        for at in captured
    )
    await db.flush()
    return term


async def make_user_language(
    db: AsyncSession,
    user: User,
    language: Language = Language.EN,
    *,
    cefr_level: str = "A1",
    new_cards_per_day: int = 10,
    reviews_per_day: int = 100,
    active: bool = True,
    created_at: datetime = DEFAULT_CREATED_AT,
) -> UserLanguage:
    row = UserLanguage(
        user_id=user.id,
        language=language.value,
        cefr_level=cefr_level,
        new_cards_per_day=new_cards_per_day,
        reviews_per_day=reviews_per_day,
        active=active,
        created_at=created_at,
        updated_at=created_at,
    )
    db.add(row)
    await db.flush()
    return row


async def make_enrichment(
    db: AsyncSession,
    term: Term,
    *,
    edited: bool = False,
    canonical: str | None = None,
    prompt_version: str = "enrich_term.v1",
    **overrides: Any,
) -> TermEnrichment:
    """Enriquecimento válido para `term` (o payload que o processamento gravaria)."""
    build = korean_enrichment_response if term.language == Language.KO else enrichment_response
    response = build(canonical or term.text, **overrides)
    result = RESULT_MODELS[Language(term.language)].model_validate(response)
    enrichment = TermEnrichment(
        term_id=term.id,
        payload=to_payload(result),
        provider="fake",
        model="fake-model",
        prompt_version=prompt_version,
        edited_by_user=edited,
    )
    db.add(enrichment)
    await db.flush()
    return enrichment


async def make_call_log(
    db: AsyncSession,
    user: User,
    cost: str,
    at: datetime,
    *,
    processing_id: uuid.UUID | None = None,
    outcome: str | None = None,
) -> None:
    db.add(
        ProviderCallLog(
            user_id=user.id,
            processing_id=processing_id or uuid.uuid4(),
            provider="fake",
            model="fake-model",
            operation="enrich_term",
            latency_ms=800,
            estimated_cost_usd=Decimal(cost),
            success=True,
            processing_outcome=outcome,
            created_at=at,
        )
    )
    await db.flush()


async def set_daily_limit(db: AsyncSession, user: User, limit: str) -> None:
    db.add(UserSettings(user_id=user.id, daily_cost_limit_usd=Decimal(limit)))
    await db.flush()


async def make_card(db: AsyncSession, term: Term, **overrides: Any) -> Card:
    """Cartão novo do termo; `overrides` ajusta qualquer coluna (fase, estabilidade...)."""
    fields: dict[str, Any] = {
        "user_id": term.user_id,
        "term_id": term.id,
        "due_at": DEFAULT_CREATED_AT,
        "term_ready_at": DEFAULT_CREATED_AT,
    }
    card = Card(**(fields | overrides))
    db.add(card)
    await db.flush()
    return card


async def make_card_in_tier(
    db: AsyncSession, term: Term, tier: int, config: ExerciseConfig | None = None, **overrides: Any
) -> Card:
    """Cartão na fase de revisão com estabilidade do degrau pedido (1 a 3), pelos limiares."""
    config = config or ExerciseConfig()
    stability = {
        1: float(config.tier2_days) / 2,
        2: float(config.tier2_days),
        3: float(config.tier3_days),
    }[tier]
    fields: dict[str, Any] = {
        "phase": Phase.REVIEW.value,
        "stability": stability,
        "difficulty": 5.0,
        "reps": 3,
        "last_review_at": DEFAULT_CREATED_AT,
    }
    return await make_card(db, term, **(fields | overrides))


async def make_term_distractors(
    db: AsyncSession,
    term: Term,
    *,
    status: MaterialStatus = MaterialStatus.READY,
    options: list[str] | None = None,
    **overrides: Any,
) -> TermDistractors:
    ready = status is MaterialStatus.READY
    fields: dict[str, Any] = {
        "user_id": term.user_id,
        "term_id": term.id,
        "enrichment_revision": term.enrichment_revision,
        "status": status.value,
        "queued_at": DEFAULT_CREATED_AT,
        "options": (options or ["inveja", "vergonha", "raiva"]) if ready else None,
        "ready_at": DEFAULT_CREATED_AT if ready else None,
    }
    row = TermDistractors(**(fields | overrides))
    db.add(row)
    await db.flush()
    return row


async def make_gap_sentence(
    db: AsyncSession,
    card: Card,
    *,
    status: MaterialStatus = MaterialStatus.READY,
    **overrides: Any,
) -> GapSentence:
    ready = status is MaterialStatus.READY
    fields: dict[str, Any] = {
        "user_id": card.user_id,
        "card_id": card.id,
        "enrichment_revision": 0,
        "status": status.value,
        "queued_at": DEFAULT_CREATED_AT,
    }
    if ready:
        fields |= {
            "sense_index": 0,
            "text": "Don't give up now.",
            "parts": [[6, 13]],
            "other_forms": ["giving up"],
            "translation_pt": "Não desista agora.",
            "translation_highlight": [4, 11],
            "ready_at": DEFAULT_CREATED_AT,
        }
    row = GapSentence(**(fields | overrides))
    db.add(row)
    await db.flush()
    return row


async def make_occurrence_translation(
    db: AsyncSession,
    occurrence: Occurrence,
    *,
    status: MaterialStatus = MaterialStatus.READY,
    **overrides: Any,
) -> OccurrenceTranslation:
    ready = status is MaterialStatus.READY
    fields: dict[str, Any] = {
        "occurrence_id": occurrence.id,
        "status": status.value,
        "translation_pt": "Não desista agora." if ready else None,
        "ready_at": DEFAULT_CREATED_AT if ready else None,
    }
    row = OccurrenceTranslation(**(fields | overrides))
    db.add(row)
    await db.flush()
    return row


def _snapshot(card: Card) -> dict[str, Any]:
    return {
        "phase": card.phase,
        "step": card.step,
        "stability": card.stability,
        "difficulty": card.difficulty,
        "due_at": card.due_at.isoformat(),
        "last_review_at": card.last_review_at.isoformat() if card.last_review_at else None,
        "reps": card.reps,
        "lapses": card.lapses,
        "front_cursor": card.front_cursor,
    }


async def make_review_log(
    db: AsyncSession,
    card: Card,
    at: datetime,
    *,
    rating: Rating | str = Rating.GOOD,
    was_new: bool = False,
    **overrides: Any,
) -> ReviewLog:
    """Log com snapshots do estado atual do cartão (antes = depois, salvo `overrides`)."""
    snapshot = _snapshot(card)
    fields: dict[str, Any] = {
        "user_id": card.user_id,
        "card_id": card.id,
        "rating": str(rating),
        "rating_source": RatingSource.USER.value,
        "exercise_type": ExerciseType.RECOGNITION.value,
        "duration_ms": 4000,
        "was_new": was_new,
        "reviewed_at": at,
        "study_day": local_date(at, DEFAULT_TIME_ZONE),
        "state_before": snapshot,
        "state_after": snapshot,
        "card_version_after": card.version,
    }
    log = ReviewLog(**(fields | overrides))
    db.add(log)
    await db.flush()
    return log


async def make_study_day(
    db: AsyncSession, user: User, day: date, *, activity_count: int = 1
) -> StudyDay:
    study_day = StudyDay(user_id=user.id, day=day, activity_count=activity_count)
    db.add(study_day)
    await db.flush()
    return study_day


async def make_audio_clip(
    db: AsyncSession,
    user: User,
    text: str,
    *,
    voice: str = "en-US-Chirp3-HD-Achird",
    status: AudioStatus = AudioStatus.PENDING,
    queued_at: datetime = DEFAULT_CREATED_AT,
    **overrides: Any,
) -> AudioClip:
    normalized = normalize_audio_text(text)
    assert normalized is not None
    clip = AudioClip(
        user_id=user.id,
        voice=voice,
        text=normalized,
        text_hash=text_hash(normalized),
        status=status.value,
        queued_at=queued_at,
        **overrides,
    )
    db.add(clip)
    await db.flush()
    return clip


async def make_tts_log(
    db: AsyncSession,
    user: User,
    characters: int | None,
    at: datetime,
    *,
    cost: str = "0",
    success: bool = True,
) -> None:
    db.add(
        ProviderCallLog(
            user_id=user.id,
            processing_id=uuid.uuid4(),
            provider="fake",
            model="fake-voice",
            operation=ProviderOperation.SYNTHESIZE_SPEECH.value,
            input_characters=characters,
            latency_ms=700,
            estimated_cost_usd=Decimal(cost),
            success=success,
            created_at=at,
        )
    )
    await db.flush()


async def make_practice_round(
    db: AsyncSession,
    user: User,
    terms: Sequence[Term],
    *,
    language: Language = Language.EN,
    created_at: datetime = DEFAULT_CREATED_AT,
) -> PracticeRound:
    """Rodada com os termos na ordem dada (posições 1..n), com o texto atual de cada um."""
    practice_round = PracticeRound(user_id=user.id, language=language.value, created_at=created_at)
    db.add(practice_round)
    await db.flush()
    db.add_all(
        PracticeRoundTerm(
            round_id=practice_round.id, position=position, term_id=term.id, term_text=term.text
        )
        for position, term in enumerate(terms, start=1)
    )
    await db.flush()
    return practice_round


def evaluation_payload(
    term_count: int = 1,
    *,
    suggested_text: str = "I gave up because I was grumpy.",
    naturalness: str = "natural",
) -> dict[str, Any]:
    """Avaliação válida (todos os termos bem usados, sem correções), como seria gravada."""
    evaluation = SentenceEvaluation.model_validate(
        {
            "terms": [
                {"term": n, "verdict": "good", "sense_used": "sense"}
                for n in range(1, term_count + 1)
            ],
            "corrections": [],
            "suggested_text": suggested_text,
            "naturalness": naturalness,
            "comment_pt": "Muito bom.",
        }
    )
    return evaluation.model_dump(mode="json")


async def make_practice_attempt(
    db: AsyncSession,
    practice_round: PracticeRound,
    *,
    text: str = "I gived up because I was grumpy",
    term_count: int = 1,
    created_at: datetime = DEFAULT_CREATED_AT,
    **overrides: Any,
) -> PracticeAttempt:
    """Tentativa avaliada; `overrides` ajusta qualquer coluna (gravação, naturalidade...)."""
    evaluation = evaluation_payload(term_count)
    fields: dict[str, Any] = {
        "round_id": practice_round.id,
        "text": text,
        "evaluation": evaluation,
        "naturalness": evaluation["naturalness"],
        "suggested_text": evaluation["suggested_text"],
        "prompt_version": "evaluate_sentence.v2.en",
        "created_at": created_at,
    }
    attempt = PracticeAttempt(**(fields | overrides))
    db.add(attempt)
    await db.flush()
    return attempt


async def make_user_session(
    db: AsyncSession, user: User, *, created_at: datetime = DEFAULT_CREATED_AT
) -> UserSession:
    session = UserSession(
        user_id=user.id,
        token_hash=uuid.uuid4().hex * 2,
        created_at=created_at,
        last_seen_at=created_at,
        expires_at=created_at + timedelta(days=60),
    )
    db.add(session)
    await db.flush()
    return session


async def make_reminder_preferences(
    db: AsyncSession,
    user: User,
    *,
    enabled: bool = True,
    reminder_time: time = DEFAULT_REMINDER_TIME,
    activated_at: datetime | None = DEFAULT_CREATED_AT,
    schedule_updated_at: datetime | None = DEFAULT_CREATED_AT,
    offers_count: int = 0,
    last_offer_at: datetime | None = None,
) -> ReminderPreferences:
    preferences = ReminderPreferences(
        user_id=user.id,
        enabled=enabled,
        reminder_time=reminder_time,
        activated_at=activated_at,
        schedule_updated_at=schedule_updated_at,
        offers_count=offers_count,
        last_offer_at=last_offer_at,
    )
    db.add(preferences)
    await db.flush()
    return preferences


async def make_push_device(
    db: AsyncSession,
    session: UserSession,
    *,
    endpoint: str | None = None,
    p256dh: str = "p256dh-key",
    auth: str = "auth-secret",
) -> PushDevice:
    device = PushDevice(
        session_id=session.id,
        endpoint=endpoint or f"https://push.example.com/{uuid.uuid4().hex}",
        p256dh=p256dh,
        auth=auth,
    )
    db.add(device)
    await db.flush()
    return device


async def make_reminder_slot(
    db: AsyncSession,
    user: User,
    day: date,
    *,
    slot: Slot = Slot.REMINDER,
    kind: NoticeKind | None = NoticeKind.DAILY,
    text_key: str | None = "daily_cards",
    variant: int | None = 0,
    created_at: datetime = DEFAULT_CREATED_AT,
) -> ReminderSlot:
    """`kind=None` grava a decisão de não avisar, sem texto nem variação."""
    row = ReminderSlot(
        user_id=user.id,
        day=day,
        slot=slot.value,
        kind=None if kind is None else kind.value,
        text_key=None if kind is None else text_key,
        variant=None if kind is None else variant,
        created_at=created_at,
    )
    db.add(row)
    await db.flush()
    return row


async def make_service_limits(db: AsyncSession, monthly: str) -> None:
    """A migração já grava a linha única: aqui só muda o valor."""
    await db.execute(update(ServiceLimits).values(monthly_cost_limit_usd=Decimal(monthly)))
    await db.flush()


async def make_invite(
    db: AsyncSession,
    *,
    token: str = "invite-token",  # noqa: S107
    note: str | None = None,
    max_accounts: int = 1,
    used_accounts: int = 0,
    expires_at: datetime = DEFAULT_CREATED_AT + timedelta(days=7),
    cancelled_at: datetime | None = None,
    created_at: datetime = DEFAULT_CREATED_AT,
) -> Invite:
    invite = Invite(
        token_hash=hash_token(token),
        note=note,
        max_accounts=max_accounts,
        used_accounts=used_accounts,
        expires_at=expires_at,
        cancelled_at=cancelled_at,
        created_at=created_at,
    )
    db.add(invite)
    await db.flush()
    return invite


async def make_google_flow(
    db: AsyncSession,
    *,
    token: str = "flow-token",  # noqa: S107
    state: str | None = "state",
    invite: Invite | None = None,
    return_to: str | None = None,
    google_sub: str | None = None,
    email: str | None = None,
    created_at: datetime = DEFAULT_CREATED_AT,
    expires_at: datetime = DEFAULT_CREATED_AT + timedelta(minutes=10),
) -> GoogleFlow:
    flow = GoogleFlow(
        token_hash=hash_token(token),
        state=state,
        nonce="nonce",
        code_verifier="verifier",
        invite_id=None if invite is None else invite.id,
        return_to=return_to,
        google_sub=google_sub,
        email=email,
        created_at=created_at,
        expires_at=expires_at,
    )
    db.add(flow)
    await db.flush()
    return flow
