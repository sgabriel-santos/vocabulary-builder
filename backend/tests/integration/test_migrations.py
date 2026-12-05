import uuid
from datetime import UTC, datetime, timedelta

import pytest
from alembic import command
from sqlalchemy import create_engine, delete, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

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
