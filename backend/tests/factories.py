"""Montagem de cenários via ORM, sem passar pelos casos de uso."""

import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import (
    AudioClip,
    Card,
    Occurrence,
    ProviderCallLog,
    ReviewLog,
    Term,
    TermEnrichment,
    User,
    UserSettings,
)
from app.application.session import SessionFactory
from app.domain.audio import AudioStatus, normalize_audio_text, text_hash
from app.domain.enrichment import EnrichmentResult, ProviderOperation, to_payload
from app.domain.review import ExerciseType, Rating, RatingSource
from app.domain.terms import TermOrigin, display_text, normalize_term
from tests.fakes.llm import enrichment_response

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
    created_at: datetime = DEFAULT_CREATED_AT,
    occurrences: list[datetime] | int = 0,
    context_sentence: str | None = None,
) -> Term:
    """Cria um termo; `occurrences` é a quantidade ou a lista de `captured_at`."""
    term = Term(
        user_id=user.id,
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
        )
        for at in captured
    )
    await db.flush()
    return term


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
    response = enrichment_response(canonical or term.text, **overrides)
    result = EnrichmentResult.model_validate(response)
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
        "state_before": snapshot,
        "state_after": snapshot,
        "card_version_after": card.version,
    }
    log = ReviewLog(**(fields | overrides))
    db.add(log)
    await db.flush()
    return log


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
