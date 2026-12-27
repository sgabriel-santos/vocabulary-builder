"""Gasto, franquia e novas tentativas seguem em Brasília, qualquer que seja a conta (RN-007)."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Occurrence, OccurrenceTranslation, TermDistractors, User
from app.application.audio import process
from app.application.audio.process import claim_next_audio
from app.application.enrichment.budget import budget_status
from app.application.exercises.reconcile import reconcile_material
from app.application.translations.reconcile import reconcile_translations
from app.domain.audio import AudioConfig
from app.domain.exercises import ExerciseConfig, MaterialStatus
from app.domain.languages import Language
from app.domain.terms import TermStatus
from tests.factories import (
    make_audio_clip,
    make_call_log,
    make_card,
    make_enrichment,
    make_occurrence_translation,
    make_term,
    make_term_distractors,
    make_tts_log,
    set_daily_limit,
)

# Meia-noite de Brasília; em Seul já é meio-dia do dia 7.
MIDNIGHT = datetime(2026, 12, 7, 3, tzinfo=UTC)
JUST_BEFORE = MIDNIGHT - timedelta(seconds=1)
AUDIO_CONFIG = AudioConfig(
    voices={Language.EN: "en-US-Chirp3-HD-Achird", Language.KO: None},
    usd_per_mchar=Decimal("30"),
    free_chars_per_month=900_000,
    stop_at_free_tier=True,
    retry_base_seconds=0,
    config_error_pause_seconds=600,
)


async def _user(db: AsyncSession) -> User:
    user = User(email="seoul@example.com", password_hash="x", time_zone="Asia/Seoul")
    db.add(user)
    await db.flush()
    return user


async def test_daily_spending_turns_at_midnight_in_brasilia(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    await make_call_log(db_session, user, "0.01", MIDNIGHT - timedelta(hours=10))

    assert (await budget_status(db_session, user.id, JUST_BEFORE)).spent == Decimal("0.01")
    assert (await budget_status(db_session, user.id, MIDNIGHT)).spent == 0


async def test_daily_limit_releases_audio_at_midnight_in_brasilia(
    db_session: AsyncSession,
) -> None:
    user = await _user(db_session)
    await set_daily_limit(db_session, user, "0.01")
    await make_call_log(db_session, user, "0.01", MIDNIGHT - timedelta(hours=10))
    await make_audio_clip(db_session, user, "give up")

    assert await claim_next_audio(db_session, JUST_BEFORE, AUDIO_CONFIG) is None
    assert await claim_next_audio(db_session, MIDNIGHT, AUDIO_CONFIG) is not None


async def test_monthly_allowance_turns_at_midnight_in_brasilia(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(process, "_free_tier_logged_for", None)
    user = await _user(db_session)
    first = datetime(2027, 1, 1, 3, tzinfo=UTC)
    # Em Seul já é janeiro; em Brasília, ainda 31 de dezembro.
    await make_tts_log(db_session, user, 900_000, first - timedelta(hours=10))
    await make_audio_clip(db_session, user, "give up")

    just_before = first - timedelta(seconds=1)
    assert await claim_next_audio(db_session, just_before, AUDIO_CONFIG) is None
    assert await claim_next_audio(db_session, first, AUDIO_CONFIG) is not None


async def test_failures_reopen_at_midnight_in_brasilia(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    term = await make_term(
        db_session, user, "give up", occurrences=1, context_sentence="I give up."
    )
    term.status = TermStatus.READY
    await make_enrichment(db_session, term)
    await make_card(db_session, term)
    occurrence = await db_session.scalar(select(Occurrence).where(Occurrence.term_id == term.id))
    assert occurrence is not None
    # Falha depois da meia-noite de Seul, no mesmo dia de Brasília do instante anterior.
    failed_at = MIDNIGHT - timedelta(hours=10)
    await make_occurrence_translation(
        db_session,
        occurrence,
        status=MaterialStatus.FAILED,
        failed_days=1,
        updated_at=failed_at,
    )
    await make_term_distractors(db_session, term, status=MaterialStatus.FAILED, attempts=3)
    await db_session.execute(update(TermDistractors).values(updated_at=failed_at))

    async def _statuses() -> list[str | None]:
        return [
            await db_session.scalar(select(OccurrenceTranslation.status)),
            await db_session.scalar(select(TermDistractors.status)),
        ]

    for now, expected in ((JUST_BEFORE, "failed"), (MIDNIGHT, "pending")):
        await reconcile_translations(db_session, now)
        await reconcile_material(db_session, ExerciseConfig(), now)
        assert await _statuses() == [expected, expected]
