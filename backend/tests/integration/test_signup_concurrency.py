"""Cadastros simultâneos com o mesmo convite, em sessões reais (critério 1, RN-002, RN-005)."""

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
import pytest_asyncio
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.adapters.db.models import Invite, User, UserLanguage, UserSession, UserSettings
from app.application.accounts.errors import EmailTaken, InviteInvalid
from app.application.accounts.invites import cancel_invite
from app.application.accounts.signup import signup_with_password
from app.application.auth.dto import LoginResult
from app.domain.enrichment import CefrLevel
from app.domain.invites import InviteStatus
from app.domain.languages import Language
from tests.factories import make_invite
from tests.fakes.clock import FakeClock
from tests.fakes.password_hasher import FakePasswordHasher

TOKEN = "signup-concurrency"
DOMAIN = "signup-concurrency.example.com"
clock = FakeClock(datetime(2025, 12, 2, 12, tzinfo=UTC))

type Sessions = async_sessionmaker[AsyncSession]


@pytest_asyncio.fixture
async def sessions(engine: AsyncEngine) -> AsyncIterator[Sessions]:
    """Linhas commitadas de verdade, apagadas no fim."""
    sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
    try:
        yield sessionmaker
    finally:
        async with sessionmaker() as db:
            await db.execute(delete(User).where(User.email.endswith(f"@{DOMAIN}")))
            await db.execute(delete(Invite))
            await db.commit()


async def _invite(sessions: Sessions, max_accounts: int) -> Invite:
    async with sessions() as db:
        invite = await make_invite(db, token=TOKEN, max_accounts=max_accounts)
        await db.commit()
    return invite


async def _signup(sessions: Sessions, name: str) -> LoginResult:
    async with sessions() as db:
        return await signup_with_password(
            db,
            FakePasswordHasher(),
            clock,
            invite_token=TOKEN,
            email=f"{name}@{DOMAIN}",
            password="secret-123",
            language=Language.EN,
            level=CefrLevel.A1,
            time_zone=None,
            ttl=timedelta(days=1),
        )


async def _totals(sessions: Sessions) -> tuple[int, int, int, int, int]:
    """Usos do convite, contas, cursos, configurações e sessões."""
    ours = select(User.id).where(User.email.endswith(f"@{DOMAIN}"))
    async with sessions() as db:
        used = (await db.scalars(select(Invite.used_accounts))).one()
        counts = [
            await db.scalar(select(func.count()).select_from(ours.subquery())) or 0,
            *[
                await db.scalar(select(func.count()).where(model.user_id.in_(ours))) or 0
                for model in (UserLanguage, UserSettings, UserSession)
            ],
        ]
    return used, counts[0], counts[1], counts[2], counts[3]


@pytest.mark.parametrize(("max_accounts", "attempts"), [(1, 5), (5, 12)])
async def test_invite_never_creates_more_accounts_than_allowed(
    sessions: Sessions, max_accounts: int, attempts: int
) -> None:
    await _invite(sessions, max_accounts)

    results = await asyncio.gather(
        *(_signup(sessions, f"user-{i}") for i in range(attempts)), return_exceptions=True
    )

    created = [r for r in results if isinstance(r, LoginResult)]
    refused = [r for r in results if isinstance(r, InviteInvalid)]
    assert (len(created), len(refused)) == (max_accounts, attempts - max_accounts)
    assert await _totals(sessions) == (max_accounts,) * 5


async def test_same_email_twice_creates_one_account_and_spends_one_use(
    sessions: Sessions,
) -> None:
    await _invite(sessions, 5)

    results = await asyncio.gather(
        _signup(sessions, "same"), _signup(sessions, "same"), return_exceptions=True
    )

    assert sorted(type(r).__name__ for r in results) == ["EmailTaken", "LoginResult"]
    assert await _totals(sessions) == (1,) * 5


async def test_signup_waiting_for_a_cancellation_is_refused(sessions: Sessions) -> None:
    invite = await _invite(sessions, 5)

    async with sessions() as cancelling:
        row = await cancelling.get_one(Invite, invite.id, with_for_update=True)
        row.cancelled_at = clock.now()
        await cancelling.flush()
        # A leitura inicial ainda vê o convite válido; o UPDATE espera o cancelamento.
        signup = asyncio.create_task(_signup(sessions, "late"))
        await asyncio.sleep(0.2)
        assert not signup.done()
        await cancelling.commit()

    with pytest.raises(InviteInvalid):
        await signup
    assert await _totals(sessions) == (0,) * 5


@pytest.mark.parametrize("email_taken", [False, True])
async def test_cancellation_waits_for_a_signup_in_progress(
    sessions: Sessions, email_taken: bool
) -> None:
    invite = await _invite(sessions, 1)

    async def _cancel() -> InviteStatus:
        async with sessions() as db:
            return await cancel_invite(db, clock, str(invite.id))

    async with sessions() as holder:
        # O mesmo e-mail, sem commit, segura o cadastro depois de ele gastar o uso.
        holder.add(User(email=f"slow@{DOMAIN}", password_hash="x"))
        await holder.flush()
        signup = asyncio.create_task(_signup(sessions, "slow"))
        await asyncio.sleep(0.2)
        cancellation = asyncio.create_task(_cancel())
        await asyncio.sleep(0.2)
        assert not signup.done()
        assert not cancellation.done()
        await (holder.commit() if email_taken else holder.rollback())

    if email_taken:
        with pytest.raises(EmailTaken):
            await signup
        # O uso voltou antes do cancelamento, que encontrou o convite válido.
        assert await cancellation is InviteStatus.VALID
        assert (await _totals(sessions))[0] == 0
    else:
        await signup
        assert await cancellation is InviteStatus.EXHAUSTED
        assert await _totals(sessions) == (1,) * 5
