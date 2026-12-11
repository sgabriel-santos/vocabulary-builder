import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import ProviderCallLog, Term, User, UserSettings
from app.application.enrichment.budget import (
    avg_cost_per_term,
    budget_status,
    limit_reached,
    spent_today,
)
from app.application.enrichment.settings import get_settings, update_settings
from app.application.languages.profile import language_settings
from app.application.review.settings import get_review_settings
from app.domain.enrichment import CefrLevel, ValidatedSettings
from app.domain.languages import Language, LanguageSettings
from app.domain.review import ReviewSettings
from tests.factories import make_user_language

# 12:00 em Brasília; o dia começou às 03:00 UTC.
NOW = datetime(2026, 12, 3, 15, tzinfo=UTC)
DAY_START = datetime(2026, 12, 3, 3, tzinfo=UTC)


async def _user(db: AsyncSession, email: str = "budget@example.com") -> User:
    user = User(email=email, password_hash="x")
    db.add(user)
    await db.flush()
    return user


async def _call(
    db: AsyncSession,
    user: User,
    cost: str,
    at: datetime = NOW,
    *,
    processing_id: uuid.UUID | None = None,
    outcome: str | None = None,
    **overrides: Any,
) -> None:
    fields: dict[str, Any] = {
        "user_id": user.id,
        "processing_id": processing_id or uuid.uuid4(),
        "provider": "fake",
        "model": "fake-model",
        "operation": "enrich_term",
        "latency_ms": 800,
        "estimated_cost_usd": Decimal(cost),
        "success": True,
        "processing_outcome": outcome,
        "created_at": at,
    }
    db.add(ProviderCallLog(**(fields | overrides)))
    await db.flush()


async def _set_limit(db: AsyncSession, user: User, limit: str) -> None:
    db.add(UserSettings(user_id=user.id, daily_cost_limit_usd=Decimal(limit)))
    await db.flush()


# --- gasto do dia (RN-014) ---


async def test_spent_today_counts_only_calls_since_midnight_in_brasilia(
    db_session: AsyncSession,
) -> None:
    user = await _user(db_session)
    await _call(db_session, user, "0.10", DAY_START - timedelta(seconds=1))
    await _call(db_session, user, "0.02", DAY_START)
    await _call(db_session, user, "0.03", NOW)

    assert await spent_today(db_session, user.id, NOW) == Decimal("0.05")


async def test_spent_today_includes_failed_calls(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    await _call(db_session, user, "0.01", success=False, error_code="http_503")

    assert await spent_today(db_session, user.id, NOW) == Decimal("0.01")


async def test_spent_today_without_calls_is_zero(db_session: AsyncSession) -> None:
    user = await _user(db_session)

    assert await spent_today(db_session, user.id, NOW) == 0


async def test_spent_today_ignores_other_users(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    other = await _user(db_session, "other@example.com")
    await _call(db_session, other, "0.40")

    assert await spent_today(db_session, user.id, NOW) == 0


async def test_calls_of_deleted_term_still_count(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    term = Term(user_id=user.id, language="en", text="x", normalized_text="x", origin="manual")
    db_session.add(term)
    await db_session.flush()
    await _call(db_session, user, "0.04", term_id=term.id)
    await db_session.delete(term)
    await db_session.flush()

    assert await spent_today(db_session, user.id, NOW) == Decimal("0.04")


async def test_new_day_resets_spending(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    await _call(db_session, user, "0.50")

    tomorrow = DAY_START + timedelta(days=1)
    assert await limit_reached(db_session, user.id, NOW) is True
    assert await limit_reached(db_session, user.id, tomorrow) is False


async def test_default_limit_is_fifty_cents(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    await _call(db_session, user, "0.49")

    status = await budget_status(db_session, user.id, NOW)

    assert (status.spent, status.limit, status.reached) == (
        Decimal("0.49"),
        Decimal("0.50"),
        False,
    )


async def test_zero_limit_is_always_reached(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    await _set_limit(db_session, user, "0")

    assert await limit_reached(db_session, user.id, NOW) is True


async def test_limit_reduced_below_spending_is_reached(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    await _call(db_session, user, "0.30")
    await _set_limit(db_session, user, "0.20")

    assert await limit_reached(db_session, user.id, NOW) is True


# --- custo médio (RF-018) ---


async def test_avg_cost_includes_retries_of_completed_processings(
    db_session: AsyncSession,
) -> None:
    user = await _user(db_session)
    with_retry, single = uuid.uuid4(), uuid.uuid4()
    await _call(db_session, user, "0", processing_id=with_retry, outcome="ready", success=False)
    await _call(db_session, user, "0.003", processing_id=with_retry, outcome="ready")
    await _call(db_session, user, "0.001", processing_id=single, outcome="unrecognized")

    assert await avg_cost_per_term(db_session, user.id, NOW) == Decimal("0.002")


async def test_avg_cost_excludes_failed_unfinished_and_old_processings(
    db_session: AsyncSession,
) -> None:
    user = await _user(db_session)
    await _call(db_session, user, "0.002", outcome="ready")
    await _call(db_session, user, "0.900", outcome="failed")
    await _call(db_session, user, "0.900", outcome=None)
    await _call(db_session, user, "0.900", NOW - timedelta(days=31), outcome="ready")

    assert await avg_cost_per_term(db_session, user.id, NOW) == Decimal("0.002")


async def test_avg_cost_without_completed_processings_is_none(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    await _call(db_session, user, "0.01", outcome="failed")

    assert await avg_cost_per_term(db_session, user.id, NOW) is None


# --- configurações (RF-017, RN-015) ---


async def test_settings_default_without_row(db_session: AsyncSession) -> None:
    user = await _user(db_session)

    settings = await get_settings(db_session, user.id)

    assert settings == ValidatedSettings(None, Decimal("0.50"))


async def test_update_settings_creates_then_updates(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    await make_user_language(db_session, user)

    await update_settings(
        db_session,
        user.id,
        Language.EN,
        LanguageSettings(CefrLevel.B2, 10, 100),
        ValidatedSettings("cycling", Decimal("1.00")),
        ReviewSettings(),
        NOW,
    )
    review = ReviewSettings(Decimal("0.85"), 20, 200, 90, 8)
    later = NOW + timedelta(hours=1)
    await update_settings(
        db_session,
        user.id,
        Language.EN,
        LanguageSettings(CefrLevel.C1, 20, 200),
        ValidatedSettings(None, Decimal("0")),
        review,
        later,
    )

    assert await get_settings(db_session, user.id) == ValidatedSettings(None, Decimal("0.00"))
    assert await get_review_settings(db_session, user.id, Language.EN) == review
    assert (await language_settings(db_session, user.id, Language.EN)).cefr_level == CefrLevel.C1
    rows = (await db_session.scalars(select(UserSettings))).all()
    assert [r.user_id for r in rows if r.user_id == user.id] == [user.id]
    row = await db_session.scalar(select(UserSettings).where(UserSettings.user_id == user.id))
    assert row is not None
    await db_session.refresh(row)
    assert row.updated_at == later


async def test_update_settings_only_touches_the_given_language(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    await make_user_language(db_session, user, Language.EN, cefr_level="B2")
    await make_user_language(db_session, user, Language.KO, cefr_level="A1", active=False)

    await update_settings(
        db_session,
        user.id,
        Language.KO,
        LanguageSettings(CefrLevel.A2, 2, 30),
        ValidatedSettings(None, Decimal("0.50")),
        ReviewSettings(),
        NOW,
    )

    en = await language_settings(db_session, user.id, Language.EN)
    ko = await language_settings(db_session, user.id, Language.KO)
    assert (en.cefr_level, en.new_cards_per_day) == (CefrLevel.B2, 10)
    assert (ko.cefr_level, ko.new_cards_per_day, ko.reviews_per_day) == (CefrLevel.A2, 2, 30)


async def test_update_settings_does_not_touch_terms(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    term = Term(
        user_id=user.id,
        language="en",
        text="x",
        normalized_text="x",
        origin="manual",
        status="ready",
    )
    db_session.add(term)
    await db_session.flush()

    await update_settings(
        db_session,
        user.id,
        Language.EN,
        LanguageSettings(CefrLevel.C2),
        ValidatedSettings(None, Decimal("0.50")),
        ReviewSettings(),
        NOW,
    )

    await db_session.refresh(term)
    assert term.status == "ready"


async def test_settings_are_per_user(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    other = await _user(db_session, "other-settings@example.com")
    await update_settings(
        db_session,
        other.id,
        Language.EN,
        LanguageSettings(CefrLevel.C2),
        ValidatedSettings("x", Decimal("5.00")),
        ReviewSettings(),
        NOW,
    )

    assert (await get_settings(db_session, user.id)).interests is None
