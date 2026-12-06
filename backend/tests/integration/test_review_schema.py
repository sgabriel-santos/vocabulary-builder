import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest
from alembic import command
from sqlalchemy import create_engine, delete, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Card, ExampleSentence, ReviewLog, Term, User, UserSettings
from app.domain.terms import TermStatus
from tests.conftest import alembic_config
from tests.factories import make_card, make_review_log, make_term

NOW = datetime(2026, 12, 6, 15, tzinfo=UTC)


async def _user(db: AsyncSession, email: str = "review@example.com") -> User:
    user = User(email=email, password_hash="x")
    db.add(user)
    await db.flush()
    return user


async def _term(db: AsyncSession, text: str = "give up") -> Term:
    return await make_term(db, await _user(db), text)


# --- cards ---


async def test_new_card_defaults(db_session: AsyncSession) -> None:
    card = await make_card(db_session, await _term(db_session))
    await db_session.refresh(card)

    assert (card.skill, card.phase, card.step) == ("meaning", "learning", 0)
    assert (card.reps, card.lapses, card.front_cursor, card.version) == (0, 0, 0, 1)
    assert card.stability is None and card.difficulty is None
    assert card.last_review_at is None
    assert card.suspended is False


async def test_one_card_per_term_and_skill(db_session: AsyncSession) -> None:
    term = await _term(db_session)
    await make_card(db_session, term)

    with pytest.raises(IntegrityError, match="uq_cards_term_id_skill"):
        await make_card(db_session, term)


async def test_deleting_term_cascades_card_and_logs(db_session: AsyncSession) -> None:
    term = await _term(db_session)
    card = await make_card(db_session, term)
    await make_review_log(db_session, card, NOW, was_new=True)

    await db_session.execute(delete(Term).where(Term.id == term.id))

    assert await db_session.scalar(select(func.count()).select_from(Card)) == 0
    assert await db_session.scalar(select(func.count()).select_from(ReviewLog)) == 0


@pytest.mark.parametrize(
    ("overrides", "constraint"),
    [
        ({"phase": "graduated"}, "ck_cards_phase"),
        ({"skill": "pronunciation"}, "ck_cards_skill"),
        ({"reps": -1}, "ck_cards_reps_non_negative"),
        ({"lapses": -1}, "ck_cards_lapses_non_negative"),
        ({"front_cursor": -1}, "ck_cards_front_cursor_non_negative"),
    ],
)
async def test_card_check_constraints(
    db_session: AsyncSession, overrides: dict[str, Any], constraint: str
) -> None:
    term = await _term(db_session)

    with pytest.raises(IntegrityError, match=constraint):
        await make_card(db_session, term, **overrides)


# --- review_logs ---


async def test_review_log_round_trips_snapshots(db_session: AsyncSession) -> None:
    card = await make_card(db_session, await _term(db_session))
    log = await make_review_log(db_session, card, NOW, front_kind="occurrence")
    await db_session.refresh(log)

    assert log.state_before["phase"] == "learning"
    assert log.state_before["due_at"] == card.due_at.isoformat()
    assert log.front_ref_id is None


@pytest.mark.parametrize(
    ("overrides", "constraint"),
    [
        ({"rating": "perfect"}, "ck_review_logs_rating"),
        ({"rating_source": "teacher"}, "ck_review_logs_rating_source"),
        ({"exercise_type": "listening"}, "ck_review_logs_exercise_type"),
        ({"front_kind": "user_sentence"}, "ck_review_logs_front_kind"),
        ({"duration_ms": -1}, "ck_review_logs_duration_ms_non_negative"),
    ],
)
async def test_review_log_check_constraints(
    db_session: AsyncSession, overrides: dict[str, Any], constraint: str
) -> None:
    card = await make_card(db_session, await _term(db_session))

    with pytest.raises(IntegrityError, match=constraint):
        await make_review_log(db_session, card, NOW, **overrides)


# --- user_settings e example_sentences ---


async def test_review_settings_defaults(db_session: AsyncSession) -> None:
    settings = UserSettings(user_id=(await _user(db_session)).id)
    db_session.add(settings)
    await db_session.flush()
    await db_session.refresh(settings)

    assert settings.desired_retention == Decimal("0.90")
    assert (
        settings.new_cards_per_day,
        settings.reviews_per_day,
        settings.mastered_stability_days,
        settings.leech_lapses,
    ) == (10, 100, 60, 5)


RANGES = {
    "desired_retention": ((Decimal("0.80"), Decimal("0.97")), (Decimal("0.79"), Decimal("0.98"))),
    "new_cards_per_day": ((0, 50), (-1, 51)),
    "reviews_per_day": ((10, 500), (9, 501)),
    "mastered_stability_days": ((14, 365), (13, 366)),
    "leech_lapses": ((2, 20), (1, 21)),
}


@pytest.mark.parametrize(
    ("column", "value"),
    [(column, value) for column, (accepted, _) in RANGES.items() for value in accepted],
)
async def test_review_settings_accept_bounds(
    db_session: AsyncSession, column: str, value: Any
) -> None:
    db_session.add(UserSettings(user_id=(await _user(db_session)).id, **{column: value}))
    await db_session.flush()


@pytest.mark.parametrize(
    ("column", "value"),
    [(column, value) for column, (_, rejected) in RANGES.items() for value in rejected],
)
async def test_review_settings_reject_out_of_range(
    db_session: AsyncSession, column: str, value: Any
) -> None:
    db_session.add(UserSettings(user_id=(await _user(db_session)).id, **{column: value}))

    with pytest.raises(IntegrityError, match=f"ck_user_settings_{column}_range"):
        await db_session.flush()


async def test_example_sentence_sense_index(db_session: AsyncSession) -> None:
    term = await _term(db_session)
    sentence = ExampleSentence(term_id=term.id, text="x", origin="ai_generated", sense_index=0)
    db_session.add(sentence)
    await db_session.flush()
    assert sentence.sense_index == 0

    db_session.add(
        ExampleSentence(term_id=term.id, text="y", origin="ai_generated", sense_index=-1)
    )
    with pytest.raises(IntegrityError, match="ck_example_sentences_sense_index_non_negative"):
        await db_session.flush()


# --- backfill da migração 0004 (RF-002, RN-008) ---


def test_migration_0004_backfills_cards_for_terms_that_reached_ready(postgres_url: str) -> None:
    cfg = alembic_config(postgres_url)
    engine = create_engine(postgres_url)
    user_id = uuid.uuid4()
    created = datetime(2026, 10, 1, 12, tzinfo=UTC)
    first_ready = datetime(2026, 10, 2, 12, tzinfo=UTC)
    # nome: (status, tem enriquecimento)
    terms = {
        "ready": (TermStatus.READY, True),
        "ready_no_log": (TermStatus.READY, True),
        "failed_enriched": (TermStatus.FAILED, True),
        "pending_enriched": (TermStatus.PENDING, True),
        "unrecognized": (TermStatus.UNRECOGNIZED, True),
        "pending_bare": (TermStatus.PENDING, False),
        "failed_bare": (TermStatus.FAILED, False),
    }
    ids = {name: uuid.uuid4() for name in terms}

    command.downgrade(cfg, "0003")
    try:
        with engine.begin() as conn:
            conn.execute(
                text("INSERT INTO users (id, email, password_hash) VALUES (:id, :e, 'x')"),
                {"id": user_id, "e": "backfill@example.com"},
            )
            conn.execute(text("INSERT INTO user_settings (user_id) VALUES (:u)"), {"u": user_id})
            for name, (status, enriched) in terms.items():
                conn.execute(
                    text(
                        "INSERT INTO terms (id, user_id, text, normalized_text, status, origin,"
                        " created_at) VALUES (:id, :u, :t, :t, :s, 'manual', :c)"
                    ),
                    {"id": ids[name], "u": user_id, "t": name, "s": status.value, "c": created},
                )
                if enriched:
                    conn.execute(
                        text(
                            "INSERT INTO term_enrichments (id, term_id, payload, provider, model,"
                            " prompt_version) VALUES (:id, :t, '{}', 'fake', 'm', 'enrich_term.v1')"
                        ),
                        {"id": uuid.uuid4(), "t": ids[name]},
                    )
            # Dois processamentos `ready` (vale o primeiro) e um `failed` anterior (ignorado).
            for outcome, at in [
                ("failed", datetime(2026, 10, 1, 13, tzinfo=UTC)),
                ("ready", datetime(2026, 10, 5, 12, tzinfo=UTC)),
                ("ready", first_ready),
            ]:
                conn.execute(
                    text(
                        "INSERT INTO provider_call_logs (id, user_id, term_id, processing_id,"
                        " provider, model, operation, latency_ms, estimated_cost_usd, success,"
                        " processing_outcome, created_at) VALUES (:id, :u, :t, :p, 'fake', 'm',"
                        " 'enrich_term', 1, 0, true, :o, :c)"
                    ),
                    {
                        "id": uuid.uuid4(),
                        "u": user_id,
                        "t": ids["ready"],
                        "p": uuid.uuid4(),
                        "o": outcome,
                        "c": at,
                    },
                )

        command.upgrade(cfg, "head")

        with engine.connect() as conn:
            cards = {
                row.text: row
                for row in conn.execute(
                    text(
                        "SELECT t.text, c.phase, c.step, c.reps, c.lapses, c.version,"
                        " c.suspended, c.stability, c.term_ready_at"
                        " FROM cards c JOIN terms t ON t.id = c.term_id WHERE c.user_id = :u"
                    ),
                    {"u": user_id},
                )
            }
            settings = conn.execute(
                text(
                    "SELECT desired_retention, new_cards_per_day, reviews_per_day,"
                    " mastered_stability_days, leech_lapses FROM user_settings WHERE user_id = :u"
                ),
                {"u": user_id},
            ).one()

        assert set(cards) == {"ready", "ready_no_log", "failed_enriched", "pending_enriched"}
        card = cards["ready"]
        assert (card.phase, card.step, card.reps, card.lapses, card.version, card.suspended) == (
            "learning",
            0,
            0,
            0,
            1,
            False,
        )
        assert card.stability is None
        assert card.term_ready_at == first_ready
        assert cards["ready_no_log"].term_ready_at == created
        assert tuple(settings) == (Decimal("0.90"), 10, 100, 60, 5)
    finally:
        command.upgrade(cfg, "head")
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM users WHERE id = :u"), {"u": user_id})
        engine.dispose()
