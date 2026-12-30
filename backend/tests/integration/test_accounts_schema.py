"""Migração 0018: credenciais, convites e fluxo do Google."""

import uuid

import pytest
from alembic import command
from sqlalchemy import create_engine, delete, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import GoogleFlow, Invite, User
from tests.conftest import alembic_config
from tests.factories import make_google_flow, make_invite


async def test_account_needs_a_credential(db_session: AsyncSession) -> None:
    db_session.add(User(email="none@example.com"))

    with pytest.raises(IntegrityError, match="ck_users_has_credential"):
        await db_session.flush()


async def test_google_sub_is_unique(db_session: AsyncSession) -> None:
    db_session.add(User(email="a@example.com", google_sub="sub"))
    await db_session.flush()
    db_session.add(User(email="b@example.com", google_sub="sub"))

    with pytest.raises(IntegrityError, match="uq_users_google_sub"):
        await db_session.flush()


async def test_invite_uses_cannot_exceed_the_maximum(db_session: AsyncSession) -> None:
    with pytest.raises(IntegrityError, match="ck_invites_used_accounts_range"):
        await make_invite(db_session, max_accounts=1, used_accounts=2)


async def test_invite_needs_at_least_one_account(db_session: AsyncSession) -> None:
    with pytest.raises(IntegrityError, match="ck_invites_max_accounts_range"):
        await make_invite(db_session, max_accounts=0)


async def test_google_identity_is_all_or_none(db_session: AsyncSession) -> None:
    with pytest.raises(IntegrityError, match="ck_google_flows_identity_all_or_none"):
        await make_google_flow(db_session, google_sub="sub")


async def test_deleting_an_invite_keeps_accounts_and_drops_flows(db_session: AsyncSession) -> None:
    invite = await make_invite(db_session)
    await make_google_flow(db_session, invite=invite)
    user = User(email="kept@example.com", password_hash="x", invite_id=invite.id)
    db_session.add(user)
    await db_session.flush()

    await db_session.execute(delete(Invite).where(Invite.id == invite.id))

    await db_session.refresh(user)
    assert user.invite_id is None
    assert await db_session.scalar(select(GoogleFlow.id)) is None


def test_migration_0018_keeps_accounts_both_ways(postgres_url: str) -> None:
    cfg = alembic_config(postgres_url)
    engine = create_engine(postgres_url)
    user_id = uuid.uuid4()
    account = text("SELECT email, password_hash FROM users WHERE id = :u")
    expected = (f"{user_id}@example.com", "hash")
    command.downgrade(cfg, "0017")
    try:
        with engine.begin() as conn:
            conn.execute(
                text("INSERT INTO users (id, email, password_hash) VALUES (:u, :e, 'hash')"),
                {"u": user_id, "e": expected[0]},
            )
        for revision in ("0018", "0017"):
            (command.upgrade if revision == "0018" else command.downgrade)(cfg, revision)
            with engine.connect() as conn:
                assert tuple(conn.execute(account, {"u": user_id}).one()) == expected
    finally:
        command.upgrade(cfg, "head")
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM users WHERE id = :u"), {"u": user_id})
        engine.dispose()


def test_migration_0018_downgrade_stops_with_google_only_accounts(postgres_url: str) -> None:
    cfg = alembic_config(postgres_url)
    engine = create_engine(postgres_url)
    user_id = uuid.uuid4()
    try:
        command.downgrade(cfg, "0018")
        with engine.begin() as conn:
            conn.execute(
                text("INSERT INTO users (id, email, google_sub) VALUES (:u, :e, 'sub')"),
                {"u": user_id, "e": f"{user_id}@example.com"},
            )

        with pytest.raises(RuntimeError, match=r"1 conta\(s\) sem senha"):
            command.downgrade(cfg, "0017")

        with engine.connect() as conn:
            assert conn.scalar(text("SELECT google_sub FROM users WHERE id = :u"), {"u": user_id})
            assert conn.scalar(text("SELECT version_num FROM alembic_version")) == "0018"
    finally:
        command.upgrade(cfg, "head")
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM users WHERE id = :u"), {"u": user_id})
        engine.dispose()
