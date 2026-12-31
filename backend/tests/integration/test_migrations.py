import json
import uuid
from datetime import UTC, date, datetime, timedelta

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine, delete, func, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.base import Base
from app.adapters.db.models import ReviewLog, User, UserSession
from tests.conftest import alembic_config
from tests.factories import make_card, make_term


def test_migrations_downgrade_to_base_and_upgrade_to_head(postgres_url: str) -> None:
    cfg = alembic_config(postgres_url)
    command.downgrade(cfg, "base")
    # Termina em head para não afetar os outros testes.
    command.upgrade(cfg, "head")


async def test_users_email_is_unique(db_session: AsyncSession) -> None:
    db_session.add(User(email="dup@example.com", password_hash="x"))
    await db_session.flush()
    db_session.add(User(email="dup@example.com", password_hash="y"))

    with pytest.raises(IntegrityError, match="uq_users_email"):
        await db_session.flush()


async def test_deleting_user_cascades_sessions(db_session: AsyncSession) -> None:
    user = User(email="cascade@example.com", password_hash="x")
    db_session.add(user)
    await db_session.flush()
    now = datetime.now(UTC)
    db_session.add(
        UserSession(
            user_id=user.id,
            token_hash=uuid.uuid4().hex * 2,
            last_seen_at=now,
            expires_at=now + timedelta(days=1),
        )
    )
    await db_session.flush()

    await db_session.execute(delete(User).where(User.id == user.id))

    count = await db_session.scalar(
        select(func.count()).select_from(UserSession).where(UserSession.user_id == user.id)
    )
    assert count == 0


def test_migration_0003_queues_e1_backlog_in_capture_order(postgres_url: str) -> None:
    cfg = alembic_config(postgres_url)
    engine = create_engine(postgres_url)
    user_id = uuid.uuid4()
    terms = {
        "older": (uuid.uuid4(), "pending", datetime(2026, 11, 1, tzinfo=UTC)),
        "newer": (uuid.uuid4(), "pending", datetime(2026, 11, 2, tzinfo=UTC)),
        "failed": (uuid.uuid4(), "failed", datetime(2026, 11, 3, tzinfo=UTC)),
    }
    command.downgrade(cfg, "0002")
    try:
        with engine.begin() as conn:
            conn.execute(
                text("INSERT INTO users (id, email, password_hash) VALUES (:id, :e, 'x')"),
                {"id": user_id, "e": "backlog@example.com"},
            )
            for name, (term_id, status, created_at) in terms.items():
                conn.execute(
                    text(
                        "INSERT INTO terms (id, user_id, text, normalized_text, status, origin,"
                        " created_at) VALUES (:id, :u, :t, :t, :s, 'manual', :c)"
                    ),
                    {"id": term_id, "u": user_id, "t": name, "s": status, "c": created_at},
                )

        command.upgrade(cfg, "head")

        with engine.connect() as conn:
            queued = dict(
                conn.execute(
                    text("SELECT text, queued_at FROM terms WHERE user_id = :u"), {"u": user_id}
                ).all()
            )
        assert queued == {
            "older": terms["older"][2],
            "newer": terms["newer"][2],
            "failed": None,
        }
    finally:
        command.upgrade(cfg, "head")
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM users WHERE id = :u"), {"u": user_id})
        engine.dispose()


def test_migration_0003_downgrade_turns_unrecognized_into_failed(postgres_url: str) -> None:
    cfg = alembic_config(postgres_url)
    engine = create_engine(postgres_url)
    user_id, term_id = uuid.uuid4(), uuid.uuid4()
    try:
        with engine.begin() as conn:
            conn.execute(
                text("INSERT INTO users (id, email, password_hash) VALUES (:id, :e, 'x')"),
                {"id": user_id, "e": "unrecognized@example.com"},
            )
            conn.execute(
                text(
                    "INSERT INTO terms (id, user_id, language, text, normalized_text, status,"
                    " origin) VALUES (:id, :u, 'en', 'asdf', 'asdf', 'unrecognized', 'manual')"
                ),
                {"id": term_id, "u": user_id},
            )

        command.downgrade(cfg, "0002")

        with engine.connect() as conn:
            status = conn.scalar(text("SELECT status FROM terms WHERE id = :id"), {"id": term_id})
        assert status == "failed"
    finally:
        command.upgrade(cfg, "head")
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM users WHERE id = :u"), {"u": user_id})
        engine.dispose()


def test_migration_0005_downgrade_drops_speech_logs_and_restores_check(postgres_url: str) -> None:
    cfg = alembic_config(postgres_url)
    engine = create_engine(postgres_url)
    user_id = uuid.uuid4()
    insert_log = text(
        "INSERT INTO provider_call_logs (id, user_id, processing_id, provider, model, operation,"
        " latency_ms, estimated_cost_usd, success)"
        " VALUES (:id, :u, :p, 'x', 'x', :op, 1, 0, true)"
    )
    try:
        with engine.begin() as conn:
            conn.execute(
                text("INSERT INTO users (id, email, password_hash) VALUES (:id, :e, 'x')"),
                {"id": user_id, "e": "speech@example.com"},
            )
            for operation in ("enrich_term", "synthesize_speech"):
                conn.execute(
                    insert_log,
                    {"id": uuid.uuid4(), "u": user_id, "p": uuid.uuid4(), "op": operation},
                )

        command.downgrade(cfg, "0004")

        with engine.connect() as conn:
            operations = conn.scalars(
                text("SELECT operation FROM provider_call_logs WHERE user_id = :u"),
                {"u": user_id},
            ).all()
        assert operations == ["enrich_term"]
        speech_log = {"id": uuid.uuid4(), "u": user_id, "p": uuid.uuid4()}
        with (
            pytest.raises(IntegrityError, match="ck_provider_call_logs_operation"),
            engine.begin() as conn,
        ):
            conn.execute(insert_log, speech_log | {"op": "synthesize_speech"})
    finally:
        command.upgrade(cfg, "head")
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM users WHERE id = :u"), {"u": user_id})
        engine.dispose()


def test_migration_0006_downgrade_drops_evaluation_logs_and_practice_tables(
    postgres_url: str,
) -> None:
    cfg = alembic_config(postgres_url)
    engine = create_engine(postgres_url)
    user_id = uuid.uuid4()
    insert_log = text(
        "INSERT INTO provider_call_logs (id, user_id, processing_id, provider, model, operation,"
        " latency_ms, estimated_cost_usd, success)"
        " VALUES (:id, :u, :p, 'x', 'x', :op, 1, 0, true)"
    )
    try:
        with engine.begin() as conn:
            conn.execute(
                text("INSERT INTO users (id, email, password_hash) VALUES (:id, :e, 'x')"),
                {"id": user_id, "e": "evaluation@example.com"},
            )
            for operation in ("synthesize_speech", "evaluate_sentence", "evaluate_sentence_repair"):
                conn.execute(
                    insert_log,
                    {"id": uuid.uuid4(), "u": user_id, "p": uuid.uuid4(), "op": operation},
                )
            conn.execute(
                text(
                    "INSERT INTO practice_rounds (id, user_id, language, created_at)"
                    " VALUES (:id, :u, 'en', :c)"
                ),
                {"id": uuid.uuid4(), "u": user_id, "c": datetime.now(UTC)},
            )

        command.downgrade(cfg, "0005")

        with engine.connect() as conn:
            operations = conn.scalars(
                text("SELECT operation FROM provider_call_logs WHERE user_id = :u"),
                {"u": user_id},
            ).all()
            tables = conn.scalars(
                text("SELECT tablename FROM pg_tables WHERE tablename LIKE 'practice_%'")
            ).all()
        assert operations == ["synthesize_speech"]
        assert tables == []
        evaluation_log = {"id": uuid.uuid4(), "u": user_id, "p": uuid.uuid4()}
        with (
            pytest.raises(IntegrityError, match="ck_provider_call_logs_operation"),
            engine.begin() as conn,
        ):
            conn.execute(insert_log, evaluation_log | {"op": "evaluate_sentence"})
    finally:
        command.upgrade(cfg, "head")
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM users WHERE id = :u"), {"u": user_id})
        engine.dispose()


def test_models_match_migrations(postgres_url: str) -> None:
    engine = create_engine(postgres_url)
    try:
        with engine.connect() as conn:
            diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    finally:
        engine.dispose()

    assert diff == []


def test_migration_0007_copies_settings_into_english_profile(postgres_url: str) -> None:
    cfg = alembic_config(postgres_url)
    engine = create_engine(postgres_url)
    with_settings, without_settings = uuid.uuid4(), uuid.uuid4()
    term_id, round_id = uuid.uuid4(), uuid.uuid4()
    command.downgrade(cfg, "0006")
    try:
        with engine.begin() as conn:
            for user_id, email in (
                (with_settings, "s7@example.com"),
                (without_settings, "n7@example.com"),
            ):
                conn.execute(
                    text("INSERT INTO users (id, email, password_hash) VALUES (:id, :e, 'x')"),
                    {"id": user_id, "e": email},
                )
            conn.execute(
                text(
                    "INSERT INTO user_settings (user_id, cefr_level, new_cards_per_day,"
                    " reviews_per_day) VALUES (:u, 'C1', 20, 200)"
                ),
                {"u": with_settings},
            )
            conn.execute(
                text(
                    "INSERT INTO terms (id, user_id, text, normalized_text, origin)"
                    " VALUES (:id, :u, 'a', 'a', 'manual')"
                ),
                {"id": term_id, "u": with_settings},
            )
            conn.execute(
                text(
                    "INSERT INTO practice_rounds (id, user_id, created_at) VALUES (:id, :u, now())"
                ),
                {"id": round_id, "u": with_settings},
            )

        command.upgrade(cfg, "head")

        with engine.connect() as conn:
            rows = conn.execute(
                text(
                    "SELECT user_id, language, cefr_level, new_cards_per_day, reviews_per_day,"
                    " active FROM user_languages WHERE user_id IN (:a, :b)"
                ),
                {"a": with_settings, "b": without_settings},
            ).all()
            term_language = conn.scalar(
                text("SELECT language FROM terms WHERE id = :id"), {"id": term_id}
            )
            round_language = conn.scalar(
                text("SELECT language FROM practice_rounds WHERE id = :id"), {"id": round_id}
            )
        assert sorted(rows, key=lambda r: r[2]) == sorted(
            [
                (without_settings, "en", "B1", 10, 100, True),
                (with_settings, "en", "C1", 20, 200, True),
            ],
            key=lambda r: r[2],
        )
        assert term_language == "en"
        assert round_language == "en"
    finally:
        command.upgrade(cfg, "head")
        with engine.begin() as conn:
            conn.execute(
                text("DELETE FROM users WHERE id IN (:a, :b)"),
                {"a": with_settings, "b": without_settings},
            )
        engine.dispose()


def test_migration_0007_downgrade_drops_non_english_data_and_restores_keys(
    postgres_url: str,
) -> None:
    cfg = alembic_config(postgres_url)
    engine = create_engine(postgres_url)
    user_id = uuid.uuid4()
    try:
        with engine.begin() as conn:
            conn.execute(
                text("INSERT INTO users (id, email, password_hash) VALUES (:id, :e, 'x')"),
                {"id": user_id, "e": "d7@example.com"},
            )
            for language in ("en", "ko"):
                conn.execute(
                    text(
                        "INSERT INTO terms (id, user_id, language, text, normalized_text, origin)"
                        " VALUES (:id, :u, :l, 'a', 'a', 'manual')"
                    ),
                    {"id": uuid.uuid4(), "u": user_id, "l": language},
                )
                conn.execute(
                    text(
                        "INSERT INTO practice_rounds (id, user_id, language, created_at)"
                        " VALUES (:id, :u, :l, now())"
                    ),
                    {"id": uuid.uuid4(), "u": user_id, "l": language},
                )

        command.downgrade(cfg, "0006")

        with engine.connect() as conn:
            terms = conn.scalar(
                text("SELECT count(*) FROM terms WHERE user_id = :u"), {"u": user_id}
            )
            rounds = conn.scalar(
                text("SELECT count(*) FROM practice_rounds WHERE user_id = :u"), {"u": user_id}
            )
            unique_constraint = conn.scalar(
                text(
                    "SELECT pg_get_constraintdef(oid) FROM pg_constraint"
                    " WHERE conname = 'uq_terms_user_id_normalized_text'"
                )
            )
            round_index = conn.scalar(
                text(
                    "SELECT indexdef FROM pg_indexes"
                    " WHERE indexname = 'ix_practice_rounds_user_id_created_at'"
                )
            )
        assert (terms, rounds) == (1, 1)
        assert unique_constraint == "UNIQUE (user_id, normalized_text)"
        assert round_index is not None and "(user_id, created_at)" in round_index
    finally:
        command.upgrade(cfg, "head")
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM users WHERE id = :u"), {"u": user_id})
        engine.dispose()


def test_migration_0008_downgrade_restores_columns_from_english_profile(
    postgres_url: str,
) -> None:
    cfg = alembic_config(postgres_url)
    engine = create_engine(postgres_url)
    user_id = uuid.uuid4()
    try:
        with engine.begin() as conn:
            conn.execute(
                text("INSERT INTO users (id, email, password_hash) VALUES (:id, :e, 'x')"),
                {"id": user_id, "e": "d8@example.com"},
            )
            conn.execute(text("INSERT INTO user_settings (user_id) VALUES (:u)"), {"u": user_id})
            for language, level, new, reviews, active in (
                ("en", "C1", 20, 200, True),
                ("ko", "A2", 3, 30, False),
            ):
                conn.execute(
                    text(
                        "INSERT INTO user_languages (user_id, language, cefr_level,"
                        " new_cards_per_day, reviews_per_day, active, created_at, updated_at)"
                        " VALUES (:u, :l, :c, :n, :r, :a, now(), now())"
                    ),
                    {"u": user_id, "l": language, "c": level, "n": new, "r": reviews, "a": active},
                )

        command.downgrade(cfg, "0007")

        with engine.connect() as conn:
            restored = conn.execute(
                text(
                    "SELECT cefr_level, new_cards_per_day, reviews_per_day"
                    " FROM user_settings WHERE user_id = :u"
                ),
                {"u": user_id},
            ).one()
        assert tuple(restored) == ("C1", 20, 200)

        command.upgrade(cfg, "head")

        with engine.connect() as conn:
            columns = set(
                conn.scalars(
                    text(
                        "SELECT column_name FROM information_schema.columns"
                        " WHERE table_name = 'user_settings'"
                    )
                )
            )
        assert not columns & {"cefr_level", "new_cards_per_day", "reviews_per_day"}
    finally:
        command.upgrade(cfg, "head")
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM users WHERE id = :u"), {"u": user_id})
        engine.dispose()


def test_migration_0009_renames_definition_and_removes_language_defaults(
    postgres_url: str,
) -> None:
    cfg = alembic_config(postgres_url)
    engine = create_engine(postgres_url)
    user_id, with_senses, without_senses = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    old = '{"canonical_form": "x", "senses": [{"definition_en": "a", "is_common": true}]}'
    new = '{"canonical_form": "x", "senses": [{"definition": "a", "is_common": true}]}'
    command.downgrade(cfg, "0008")
    try:
        with engine.begin() as conn:
            conn.execute(
                text("INSERT INTO users (id, email, password_hash) VALUES (:id, :e, 'x')"),
                {"id": user_id, "e": "m0009@example.com"},
            )
            for term_id, payload in ((with_senses, old), (without_senses, '{"senses": []}')):
                conn.execute(
                    text(
                        "INSERT INTO terms (id, user_id, text, normalized_text, origin)"
                        " VALUES (:id, :u, :t, :t, 'manual')"
                    ),
                    {"id": term_id, "u": user_id, "t": str(term_id)},
                )
                conn.execute(
                    text(
                        "INSERT INTO term_enrichments (id, term_id, payload, provider, model,"
                        " prompt_version) VALUES (gen_random_uuid(), :id,"
                        " CAST(:p AS jsonb), 'p', 'm', 'v')"
                    ),
                    {"id": term_id, "p": payload},
                )

        command.upgrade(cfg, "0009")
        with engine.connect() as conn:
            payloads = dict(
                conn.execute(text("SELECT term_id, payload::text FROM term_enrichments")).all()
            )
            assert json.loads(payloads[with_senses]) == json.loads(new)
            assert json.loads(payloads[without_senses]) == {"senses": []}

        with engine.begin() as conn, pytest.raises(IntegrityError, match="language"):
            conn.execute(
                text(
                    "INSERT INTO terms (id, user_id, text, normalized_text, origin)"
                    " VALUES (gen_random_uuid(), :u, 'z', 'z', 'manual')"
                ),
                {"u": user_id},
            )

        command.downgrade(cfg, "0008")
        with engine.connect() as conn:
            restored = conn.scalar(
                text("SELECT payload::text FROM term_enrichments WHERE term_id = :t"),
                {"t": with_senses},
            )
        assert json.loads(restored or "{}") == json.loads(old)
    finally:
        command.upgrade(cfg, "head")
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM users WHERE id = :u"), {"u": user_id})
        engine.dispose()


def test_migration_0011_recovers_study_days_from_reviews_and_attempts(postgres_url: str) -> None:
    cfg = alembic_config(postgres_url)
    engine = create_engine(postgres_url)
    first, second = uuid.uuid4(), uuid.uuid4()
    command.downgrade(cfg, "0010")
    try:
        with engine.begin() as conn:
            cards = {}
            for user_id, email in ((first, "a0011@example.com"), (second, "b0011@example.com")):
                conn.execute(
                    text("INSERT INTO users (id, email, password_hash) VALUES (:id, :e, 'x')"),
                    {"id": user_id, "e": email},
                )
                for language in ("en", "ko"):
                    term_id, card_id = uuid.uuid4(), uuid.uuid4()
                    conn.execute(
                        text(
                            "INSERT INTO terms (id, user_id, language, text, normalized_text,"
                            " origin) VALUES (:id, :u, :l, 'a', 'a', 'manual')"
                        ),
                        {"id": term_id, "u": user_id, "l": language},
                    )
                    conn.execute(
                        text(
                            "INSERT INTO cards (id, user_id, term_id, due_at, term_ready_at)"
                            " VALUES (:id, :u, :t, now(), now())"
                        ),
                        {"id": card_id, "u": user_id, "t": term_id},
                    )
                    cards[user_id, language] = card_id

            def review(user_id: uuid.UUID, language: str, at: datetime) -> None:
                conn.execute(
                    text(
                        "INSERT INTO review_logs (id, user_id, card_id, rating, rating_source,"
                        " exercise_type, duration_ms, was_new, reviewed_at, state_before,"
                        " state_after, card_version_after) VALUES (gen_random_uuid(), :u, :c,"
                        " 'good', 'user', 'recognition', 1, false, :at, '{}', '{}', 1)"
                    ),
                    {"u": user_id, "c": cards[user_id, language], "at": at},
                )

            # 02:59 UTC ainda é o dia anterior em Brasília; 03:00 UTC já é o dia.
            review(first, "en", datetime(2026, 12, 10, 2, 59, tzinfo=UTC))
            review(first, "en", datetime(2026, 12, 10, 3, 0, tzinfo=UTC))
            review(first, "en", datetime(2026, 12, 11, 15, 0, tzinfo=UTC))
            review(first, "ko", datetime(2026, 12, 11, 16, 0, tzinfo=UTC))
            review(second, "en", datetime(2026, 12, 11, 15, 0, tzinfo=UTC))

            round_id = uuid.uuid4()
            conn.execute(
                text(
                    "INSERT INTO practice_rounds (id, user_id, language, created_at)"
                    " VALUES (:id, :u, 'en', now())"
                ),
                {"id": round_id, "u": first},
            )
            for at in (
                datetime(2026, 12, 10, 12, 0, tzinfo=UTC),
                datetime(2026, 12, 12, 12, 0, tzinfo=UTC),
            ):
                conn.execute(
                    text(
                        "INSERT INTO practice_attempts (id, round_id, text, evaluation,"
                        " naturalness, suggested_text, prompt_version, created_at) VALUES"
                        " (gen_random_uuid(), :r, 'x', '{}', 'natural', 'x', 'v', :at)"
                    ),
                    {"r": round_id, "at": at},
                )

        rows_query = text(
            "SELECT day, activity_count FROM study_days WHERE user_id = :u ORDER BY day"
        )
        expected_first = [
            (date(2026, 12, 9), 1),
            (date(2026, 12, 10), 2),  # revisão e prática
            (date(2026, 12, 11), 2),  # dois idiomas
            (date(2026, 12, 12), 1),  # só prática
        ]
        # Descer e subir de novo recupera os mesmos dias.
        for _ in range(2):
            command.upgrade(cfg, "0011")
            with engine.connect() as conn:
                assert [tuple(r) for r in conn.execute(rows_query, {"u": first})] == expected_first
                assert [tuple(r) for r in conn.execute(rows_query, {"u": second})] == [
                    (date(2026, 12, 11), 1)
                ]
                assert conn.scalar(text("SELECT bool_or(beyond_goal) FROM review_logs")) is False
            command.downgrade(cfg, "0010")

        command.upgrade(cfg, "0011")
        with (
            pytest.raises(IntegrityError, match="ck_study_days_activity_count_positive"),
            engine.begin() as conn,
        ):
            conn.execute(text("INSERT INTO study_days VALUES (:u, '2026-01-01', 0)"), {"u": first})
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM users WHERE id = :u"), {"u": first})
        with engine.connect() as conn:
            assert conn.execute(rows_query, {"u": first}).all() == []
            assert len(conn.execute(rows_query, {"u": second}).all()) == 1
    finally:
        command.upgrade(cfg, "head")
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM users WHERE id IN (:a, :b)"), {"a": first, "b": second})
        engine.dispose()


def test_migration_0012_downgrade_drops_translation_logs_and_table(postgres_url: str) -> None:
    cfg = alembic_config(postgres_url)
    engine = create_engine(postgres_url)
    user_id = uuid.uuid4()
    insert_log = text(
        "INSERT INTO provider_call_logs (id, user_id, processing_id, provider, model, operation,"
        " latency_ms, estimated_cost_usd, success)"
        " VALUES (:id, :u, :p, 'x', 'x', :op, 1, 0, true)"
    )
    try:
        with engine.begin() as conn:
            conn.execute(
                text("INSERT INTO users (id, email, password_hash) VALUES (:id, :e, 'x')"),
                {"id": user_id, "e": "a0012@example.com"},
            )
            for operation in ("gap_sentence", "translate_context", "translate_context_repair"):
                conn.execute(
                    insert_log,
                    {"id": uuid.uuid4(), "u": user_id, "p": uuid.uuid4(), "op": operation},
                )

        command.downgrade(cfg, "0011")

        with engine.connect() as conn:
            operations = conn.scalars(
                text("SELECT operation FROM provider_call_logs WHERE user_id = :u"),
                {"u": user_id},
            ).all()
            table = conn.scalar(text("SELECT to_regclass('occurrence_translations')"))
        assert operations == ["gap_sentence"]
        assert table is None
        translation_log = {"id": uuid.uuid4(), "u": user_id, "p": uuid.uuid4()}
        with (
            pytest.raises(IntegrityError, match="ck_provider_call_logs_operation"),
            engine.begin() as conn,
        ):
            conn.execute(insert_log, translation_log | {"op": "translate_context"})

        command.upgrade(cfg, "0012")
    finally:
        command.upgrade(cfg, "head")
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM users WHERE id = :u"), {"u": user_id})
        engine.dispose()


def test_migration_0014_creates_and_drops_the_reminder_tables(postgres_url: str) -> None:
    cfg = alembic_config(postgres_url)
    engine = create_engine(postgres_url)
    tables = {"reminder_preferences", "push_devices", "reminder_slots"}
    try:
        command.downgrade(cfg, "0013")
        assert not tables & set(inspect(engine).get_table_names())
        command.upgrade(cfg, "0014")
        assert tables <= set(inspect(engine).get_table_names())
    finally:
        command.upgrade(cfg, "head")
        engine.dispose()


def test_migration_0016_keeps_old_reviews_on_the_brasilia_day(postgres_url: str) -> None:
    cfg = alembic_config(postgres_url)
    engine = create_engine(postgres_url)
    user_id, term_id, card_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    insert = (
        "INSERT INTO review_logs (id, user_id, card_id, rating, rating_source, exercise_type,"
        " duration_ms, was_new, reviewed_at, state_before, state_after, card_version_after)"
        " VALUES (gen_random_uuid(), :u, :c, 'good', 'user', 'recognition', 1, false, :at,"
        " '{}', '{}', 1)"
    )
    days = text("SELECT study_day FROM review_logs WHERE user_id = :u ORDER BY reviewed_at")
    command.downgrade(cfg, "0015")
    try:
        with engine.begin() as conn:
            conn.execute(
                text("INSERT INTO users (id, email, password_hash) VALUES (:id, :e, 'x')"),
                {"id": user_id, "e": "a0016@example.com"},
            )
            conn.execute(
                text(
                    "INSERT INTO terms (id, user_id, language, text, normalized_text, origin)"
                    " VALUES (:id, :u, 'en', 'a', 'a', 'manual')"
                ),
                {"id": term_id, "u": user_id},
            )
            conn.execute(
                text(
                    "INSERT INTO cards (id, user_id, term_id, due_at, term_ready_at)"
                    " VALUES (:id, :u, :t, now(), now())"
                ),
                {"id": card_id, "u": user_id, "t": term_id},
            )
            # 02:59 UTC ainda é o dia anterior em Brasília; 03:00 UTC já é o dia.
            for minute in (datetime(2026, 12, 10, 2, 59), datetime(2026, 12, 10, 3, 0)):
                conn.execute(
                    text(insert), {"u": user_id, "c": card_id, "at": minute.replace(tzinfo=UTC)}
                )

        expected = [date(2026, 12, 9), date(2026, 12, 10)]
        for _ in range(2):
            command.upgrade(cfg, "0016")
            with engine.connect() as conn:
                assert conn.scalars(days, {"u": user_id}).all() == expected
            command.downgrade(cfg, "0015")

        command.upgrade(cfg, "0016")
        with engine.begin() as conn:
            # A imagem anterior não grava a coluna.
            conn.execute(
                text(insert),
                {"u": user_id, "c": card_id, "at": datetime(2027, 1, 1, tzinfo=UTC)},
            )
            today = conn.scalar(text("SELECT (now() AT TIME ZONE 'America/Sao_Paulo')::date"))
            assert conn.scalars(days, {"u": user_id}).all() == [*expected, today]
    finally:
        command.upgrade(cfg, "head")
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM users WHERE id = :u"), {"u": user_id})
        engine.dispose()


def test_migration_0017_keeps_current_limits_and_interests(postgres_url: str) -> None:
    cfg = alembic_config(postgres_url)
    engine = create_engine(postgres_url)
    without_row, custom = uuid.uuid4(), uuid.uuid4()
    ids = [without_row, custom]
    settings = text(
        "SELECT user_id, daily_cost_limit_usd::text, interests, interest_topics"
        " FROM user_settings WHERE user_id = ANY(:ids)"
    )
    command.downgrade(cfg, "0016")
    try:
        with engine.begin() as conn:
            for user_id in ids:
                conn.execute(
                    text("INSERT INTO users (id, email, password_hash) VALUES (:id, :e, 'x')"),
                    {"id": user_id, "e": f"{user_id}@example.com"},
                )
            conn.execute(
                text(
                    "INSERT INTO user_settings (user_id, daily_cost_limit_usd, interests)"
                    " VALUES (:u, 0.75, 'k-pop e café')"
                ),
                {"u": custom},
            )

        expected = {
            without_row: ("0.50", None, []),
            custom: ("0.75", "k-pop e café", []),
        }
        for _ in range(2):
            command.upgrade(cfg, "0017")
            with engine.connect() as conn:
                rows = conn.execute(settings, {"ids": ids}).all()
                assert {row[0]: tuple(row[1:]) for row in rows} == expected
                assert conn.execute(
                    text("SELECT id, monthly_cost_limit_usd::text FROM service_limits")
                ).all() == [(1, "20.00")]
            command.downgrade(cfg, "0016")
    finally:
        command.upgrade(cfg, "head")
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM users WHERE id = ANY(:ids)"), {"ids": ids})
        engine.dispose()


def test_migration_0019_keeps_old_occurrences_and_drops_suggestion_logs(
    postgres_url: str,
) -> None:
    cfg = alembic_config(postgres_url)
    engine = create_engine(postgres_url)
    user_id, term_id = uuid.uuid4(), uuid.uuid4()
    insert_log = text(
        "INSERT INTO provider_call_logs (id, user_id, processing_id, provider, model, operation,"
        " latency_ms, estimated_cost_usd, success)"
        " VALUES (gen_random_uuid(), :u, gen_random_uuid(), 'x', 'x', :op, 1, 0, true)"
    )
    insert_occurrence = text(
        "INSERT INTO occurrences (id, term_id, original_text, captured_at)"
        " VALUES (gen_random_uuid(), :t, 'a', now())"
    )
    occurrences = text(
        "SELECT source_text_pt, source_distinction_pt FROM occurrences WHERE term_id = :t"
    )
    command.downgrade(cfg, "0018")
    try:
        with engine.begin() as conn:
            conn.execute(
                text("INSERT INTO users (id, email, password_hash) VALUES (:id, :e, 'x')"),
                {"id": user_id, "e": "a0019@example.com"},
            )
            conn.execute(
                text(
                    "INSERT INTO terms (id, user_id, language, text, normalized_text, origin)"
                    " VALUES (:id, :u, 'en', 'a', 'a', 'manual')"
                ),
                {"id": term_id, "u": user_id},
            )
            conn.execute(insert_occurrence, {"t": term_id})

        command.upgrade(cfg, "0019")
        with engine.begin() as conn:
            assert conn.execute(occurrences, {"t": term_id}).all() == [(None, None)]
            for operation in ("enrich_term", "suggest_term", "suggest_term_repair"):
                conn.execute(insert_log, {"u": user_id, "op": operation})
        with (
            pytest.raises(IntegrityError, match="distinction_requires_source_text"),
            engine.begin() as conn,
        ):
            conn.execute(text("UPDATE occurrences SET source_distinction_pt = 'x'"))

        command.downgrade(cfg, "0018")
        with engine.connect() as conn:
            operations = conn.scalars(
                text("SELECT operation FROM provider_call_logs WHERE user_id = :u"),
                {"u": user_id},
            ).all()
        assert operations == ["enrich_term"]
        columns = {c["name"] for c in inspect(engine).get_columns("occurrences")}
        assert not columns & {"source_text_pt", "source_distinction_pt"}
        with (
            pytest.raises(IntegrityError, match="ck_provider_call_logs_operation"),
            engine.begin() as conn,
        ):
            conn.execute(insert_log, {"u": user_id, "op": "suggest_term"})
    finally:
        command.upgrade(cfg, "head")
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM users WHERE id = :u"), {"u": user_id})
        engine.dispose()


async def test_service_limits_refuses_a_second_row(db_session: AsyncSession) -> None:
    with pytest.raises(IntegrityError, match="ck_service_limits_single_row"):
        await db_session.execute(text("INSERT INTO service_limits (id) VALUES (2)"))


async def test_review_log_without_study_day_is_refused(db_session: AsyncSession) -> None:
    user = User(email="study-day@example.com", password_hash="x")
    db_session.add(user)
    await db_session.flush()
    term = await make_term(db_session, user, "give up")
    card = await make_card(db_session, term, due_at=datetime(2026, 12, 10, tzinfo=UTC))
    db_session.add(
        ReviewLog(
            user_id=user.id,
            card_id=card.id,
            rating="good",
            rating_source="user",
            exercise_type="recognition",
            duration_ms=1,
            was_new=True,
            reviewed_at=card.due_at,
            state_before={},
            state_after={},
            card_version_after=1,
        )
    )

    with pytest.raises(IntegrityError, match="study_day"):
        await db_session.flush()
