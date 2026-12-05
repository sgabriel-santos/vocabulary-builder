import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import (
    ExampleSentence,
    Occurrence,
    ProviderCallLog,
    Term,
    TermEnrichment,
    User,
    UserSettings,
)

NOW = datetime(2026, 1, 1, 12, tzinfo=UTC)


async def _user(db: AsyncSession, email: str = "enrichment@example.com") -> User:
    user = User(email=email, password_hash="x")
    db.add(user)
    await db.flush()
    return user


async def _term(db: AsyncSession, user: User, text: str = "give up", **overrides: Any) -> Term:
    fields: dict[str, Any] = {
        "user_id": user.id,
        "text": text,
        "normalized_text": text,
        "origin": "manual",
    }
    term = Term(**(fields | overrides))
    db.add(term)
    await db.flush()
    return term


def _enrichment(term: Term) -> TermEnrichment:
    return TermEnrichment(
        term_id=term.id,
        payload={"senses": []},
        provider="gemini",
        model="gemini-2.5-flash-lite",
        prompt_version="enrich_term.v1",
    )


def _call_log(user: User, term: Term | None, **overrides: Any) -> ProviderCallLog:
    fields: dict[str, Any] = {
        "user_id": user.id,
        "term_id": term.id if term else None,
        "processing_id": uuid.uuid4(),
        "provider": "gemini",
        "model": "gemini-2.5-flash-lite",
        "operation": "enrich_term",
        "latency_ms": 900,
        "estimated_cost_usd": Decimal("0.00075"),
        "success": True,
    }
    return ProviderCallLog(**(fields | overrides))


async def test_new_term_columns_default(db_session: AsyncSession) -> None:
    term = await _term(db_session, await _user(db_session))
    await db_session.refresh(term)

    assert term.queued_at is None
    assert term.processing_id is None
    assert term.reprocess_requested is False
    assert term.text_confirmed is False
    assert term.new_context_pending is False
    assert term.merge_target_id is None


async def test_term_accepts_unrecognized_status(db_session: AsyncSession) -> None:
    await _term(db_session, await _user(db_session), status="unrecognized")


async def test_enrichment_is_unique_per_term(db_session: AsyncSession) -> None:
    term = await _term(db_session, await _user(db_session))
    db_session.add(_enrichment(term))
    await db_session.flush()
    db_session.add(_enrichment(term))

    with pytest.raises(IntegrityError, match="uq_term_enrichments_term_id"):
        await db_session.flush()


async def test_enrichment_payload_round_trips_as_json(db_session: AsyncSession) -> None:
    term = await _term(db_session, await _user(db_session))
    enrichment = _enrichment(term)
    enrichment.payload = {"senses": [{"translation_pt": "desistir"}], "register": "neutral"}
    db_session.add(enrichment)
    await db_session.flush()

    translation = await db_session.scalar(
        select(TermEnrichment.payload["senses"][0]["translation_pt"].astext).where(
            TermEnrichment.term_id == term.id
        )
    )
    assert translation == "desistir"


async def test_deleting_term_cascades_enrichment_and_sentences(db_session: AsyncSession) -> None:
    term = await _term(db_session, await _user(db_session))
    db_session.add(_enrichment(term))
    db_session.add(ExampleSentence(term_id=term.id, text="Don't give up.", origin="ai_generated"))
    await db_session.flush()

    await db_session.execute(delete(Term).where(Term.id == term.id))

    for model in (TermEnrichment, ExampleSentence):
        count = await db_session.scalar(
            select(func.count()).select_from(model).where(model.term_id == term.id)
        )
        assert count == 0


async def test_deleting_merge_target_clears_proposal(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    target = await _term(db_session, user, "give up")
    proposer = await _term(db_session, user, "gave up", merge_target_id=target.id)

    await db_session.execute(delete(Term).where(Term.id == target.id))
    await db_session.refresh(proposer)

    assert proposer.merge_target_id is None


async def test_call_log_survives_term_deletion(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    term = await _term(db_session, user)
    log = _call_log(user, term)
    db_session.add(log)
    await db_session.flush()

    await db_session.execute(delete(Term).where(Term.id == term.id))
    await db_session.refresh(log)

    assert log.term_id is None
    assert log.estimated_cost_usd == Decimal("0.00075000")


async def test_deleting_user_cascades_settings_and_call_logs(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    db_session.add(UserSettings(user_id=user.id))
    db_session.add(_call_log(user, None))
    await db_session.flush()

    await db_session.execute(delete(User).where(User.id == user.id))

    for model in (UserSettings, ProviderCallLog):
        count = await db_session.scalar(
            select(func.count()).select_from(model).where(model.user_id == user.id)
        )
        assert count == 0


async def test_user_settings_defaults(db_session: AsyncSession) -> None:
    settings = UserSettings(user_id=(await _user(db_session)).id)
    db_session.add(settings)
    await db_session.flush()
    await db_session.refresh(settings)

    assert settings.cefr_level == "B1"
    assert settings.interests is None
    assert settings.daily_cost_limit_usd == Decimal("0.50")


@pytest.mark.parametrize("limit", [Decimal("0.00"), Decimal("10.00")])
async def test_user_settings_accepts_limit_bounds(db_session: AsyncSession, limit: Decimal) -> None:
    db_session.add(UserSettings(user_id=(await _user(db_session)).id, daily_cost_limit_usd=limit))
    await db_session.flush()


@pytest.mark.parametrize(
    ("overrides", "constraint"),
    [
        ({"cefr_level": "D1"}, "ck_user_settings_cefr_level"),
        ({"daily_cost_limit_usd": Decimal("10.01")}, "ck_user_settings_daily_cost_limit_range"),
        ({"daily_cost_limit_usd": Decimal("-0.01")}, "ck_user_settings_daily_cost_limit_range"),
    ],
)
async def test_user_settings_check_constraints(
    db_session: AsyncSession, overrides: dict[str, Any], constraint: str
) -> None:
    db_session.add(UserSettings(user_id=(await _user(db_session)).id, **overrides))

    with pytest.raises(IntegrityError, match=constraint):
        await db_session.flush()


async def test_example_sentence_origin_check(db_session: AsyncSession) -> None:
    term = await _term(db_session, await _user(db_session))
    db_session.add(ExampleSentence(term_id=term.id, text="x", origin="imported"))

    with pytest.raises(IntegrityError, match="ck_example_sentences_origin"):
        await db_session.flush()


@pytest.mark.parametrize(
    ("overrides", "constraint"),
    [
        ({"operation": "translate"}, "ck_provider_call_logs_operation"),
        ({"processing_outcome": "pending"}, "ck_provider_call_logs_processing_outcome"),
    ],
)
async def test_call_log_check_constraints(
    db_session: AsyncSession, overrides: dict[str, Any], constraint: str
) -> None:
    user = await _user(db_session)
    db_session.add(_call_log(user, None, **overrides))

    with pytest.raises(IntegrityError, match=constraint):
        await db_session.flush()


async def test_occurrence_sense_index_must_be_non_negative(db_session: AsyncSession) -> None:
    term = await _term(db_session, await _user(db_session))
    db_session.add(
        Occurrence(term_id=term.id, original_text="give up", captured_at=NOW, sense_index=-1)
    )

    with pytest.raises(IntegrityError, match="ck_occurrences_sense_index_non_negative"):
        await db_session.flush()
