import uuid
from datetime import UTC, datetime, timedelta

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine, delete, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.base import Base
from app.adapters.db.models import User, UserSession
from tests.conftest import alembic_config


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
                    "INSERT INTO terms (id, user_id, text, normalized_text, status, origin)"
                    " VALUES (:id, :u, 'asdf', 'asdf', 'unrecognized', 'manual')"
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
                text("INSERT INTO practice_rounds (id, user_id, created_at) VALUES (:id, :u, :c)"),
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
