"""Conta criada com convite (RF-003, RN-001, RN-002, RN-005, RN-009)."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from structlog.testing import capture_logs

from app.adapters.db.models import (
    GoogleFlow,
    Invite,
    User,
    UserLanguage,
    UserSession,
    UserSettings,
)
from app.application.accounts import signup
from app.application.accounts.errors import EmailTaken, InviteInvalid
from app.application.accounts.signup import (
    GoogleCredential,
    check_signup_email,
    create_account,
    signup_with_password,
)
from app.application.auth.dto import LoginResult
from app.application.auth.login import login
from app.domain.auth import InvalidEmail, InvalidPassword, hash_token
from app.domain.enrichment import CefrLevel
from app.domain.languages import Language
from tests.factories import make_google_flow, make_invite
from tests.fakes.clock import FakeClock
from tests.fakes.password_hasher import FakePasswordHasher

NOW = datetime(2025, 12, 2, 12, tzinfo=UTC)
TTL = timedelta(days=60)
TOKEN = "invite-token"
PASSWORD = "secret-123"

clock = FakeClock(NOW)


@pytest.fixture(autouse=True)
def _fresh_logger(monkeypatch: pytest.MonkeyPatch) -> None:
    """O logger do módulo pode estar em cache do structlog, fora do alcance do `capture_logs`."""
    monkeypatch.setattr(signup, "logger", structlog.get_logger(signup.__name__))


class _CountingHasher(FakePasswordHasher):
    def __init__(self) -> None:
        self.hashes = 0

    def hash(self, password: str) -> str:
        self.hashes += 1
        return super().hash(password)


async def _signup(
    db: AsyncSession, hasher: FakePasswordHasher | None = None, **overrides: Any
) -> LoginResult:
    values: dict[str, Any] = {
        "invite_token": TOKEN,
        "email": "ana@example.com",
        "password": PASSWORD,
        "language": Language.KO,
        "level": CefrLevel.B1,
        "time_zone": "America/Manaus",
        "ttl": TTL,
        **overrides,
    }
    return await signup_with_password(db, hasher or FakePasswordHasher(), clock, **values)


async def _count(db: AsyncSession, model: type[Any]) -> int:
    return await db.scalar(select(func.count()).select_from(model)) or 0


async def _used(db: AsyncSession, invite_id: uuid.UUID) -> int | None:
    return await db.scalar(select(Invite.used_accounts).where(Invite.id == invite_id))


async def test_signup_creates_the_whole_account_and_spends_one_use(
    db_session: AsyncSession,
) -> None:
    invite = await make_invite(db_session)

    with capture_logs() as logs:
        session = await _signup(db_session, email=" Ana@Example.com ")

    user = (await db_session.scalars(select(User))).one()
    assert (user.email, user.password_hash, user.google_sub) == (
        "ana@example.com",
        f"fake${PASSWORD}",
        None,
    )
    assert (user.time_zone, user.time_zone_changed_at) == ("America/Manaus", None)
    assert user.invite_id == invite.id
    assert await _used(db_session, invite.id) == 1

    course = (await db_session.scalars(select(UserLanguage))).one()
    assert (course.user_id, course.language, course.cefr_level) == (user.id, "ko", "B1")
    assert (course.new_cards_per_day, course.reviews_per_day, course.active) == (10, 100, True)
    settings = (await db_session.scalars(select(UserSettings))).one()
    assert (settings.user_id, settings.daily_cost_limit_usd) == (user.id, Decimal("0.20"))
    assert (settings.interests, settings.interest_topics) == (None, [])

    stored = (await db_session.scalars(select(UserSession))).one()
    assert (stored.user_id, stored.token_hash) == (user.id, hash_token(session.token))
    assert stored.expires_at == session.expires_at == NOW + TTL

    assert logs == [
        {
            "event": "account_created",
            "log_level": "info",
            "user_id": str(user.id),
            "method": "password",
            "invite_id": str(invite.id),
        }
    ]
    # A conta entra com a senha escolhida.
    await login(
        db_session,
        FakePasswordHasher(),
        clock,
        email="ana@example.com",
        password=PASSWORD,
        ttl=TTL,
    )


@pytest.mark.parametrize("time_zone", [None, "", "Mars/Olympus", "../etc/passwd"])
async def test_unknown_time_zone_is_stored_as_null(
    db_session: AsyncSession, time_zone: str | None
) -> None:
    await make_invite(db_session)

    await _signup(db_session, time_zone=time_zone)

    assert (await db_session.scalars(select(User.time_zone))).one() is None


@pytest.mark.parametrize(
    "state",
    [
        {"cancelled_at": NOW},
        {"used_accounts": 1},
        {"expires_at": NOW},
        {"token": "another-token"},
    ],
    ids=["cancelled", "exhausted", "expired", "unknown"],
)
async def test_unusable_invite_creates_nothing_and_skips_the_hash(
    db_session: AsyncSession, state: dict[str, Any]
) -> None:
    invite_id = (await make_invite(db_session, **state)).id
    await db_session.commit()
    hasher = _CountingHasher()

    with pytest.raises(InviteInvalid):
        await _signup(db_session, hasher)
    with pytest.raises(InviteInvalid):
        await check_signup_email(db_session, clock, invite_token=TOKEN, email="another@example.com")
    # A trava vale por si, sem a conferência prévia.
    with pytest.raises(InviteInvalid):
        await create_account(
            db_session,
            clock,
            invite=TOKEN,
            credential=GoogleCredential("sub", uuid.uuid7()),
            email="ana@example.com",
            language=Language.EN,
            level=CefrLevel.A1,
            time_zone=None,
            ttl=TTL,
        )

    assert hasher.hashes == 0
    assert await _count(db_session, User) == 0
    assert await _used(db_session, invite_id) == state.get("used_accounts", 0)


async def test_taken_email_gives_the_use_back(db_session: AsyncSession) -> None:
    invite_id = (await make_invite(db_session, max_accounts=2)).id
    await _signup(db_session)
    owner_id = (await db_session.scalars(select(User.id))).one()

    with pytest.raises(EmailTaken):
        await check_signup_email(db_session, clock, invite_token=TOKEN, email=" ANA@example.com ")
    with pytest.raises(EmailTaken):
        await _signup(db_session, email="ANA@example.com")
    # O e-mail pode ser tomado depois da conferência: o INSERT é que decide.
    with pytest.raises(EmailTaken):
        await create_account(
            db_session,
            clock,
            invite=invite_id,
            credential=GoogleCredential("sub", uuid.uuid7()),
            email="ANA@example.com",
            language=Language.EN,
            level=CefrLevel.A1,
            time_zone=None,
            ttl=TTL,
        )

    assert await _used(db_session, invite_id) == 1
    assert (await db_session.scalars(select(User.id))).all() == [owner_id]
    assert await _count(db_session, UserSession) == 1


async def test_bad_email_or_password_spends_nothing(db_session: AsyncSession) -> None:
    invite = await make_invite(db_session)

    with pytest.raises(InvalidEmail):
        await check_signup_email(db_session, clock, invite_token=TOKEN, email="ana")
    with pytest.raises(InvalidEmail):
        await _signup(db_session, email="ana")
    with pytest.raises(InvalidPassword):
        await _signup(db_session, password="1234567")

    assert await _used(db_session, invite.id) == 0
    assert await _count(db_session, User) == 0


async def test_google_account_has_no_password_and_consumes_the_flow(
    db_session: AsyncSession,
) -> None:
    invite = await make_invite(db_session)
    flow = await make_google_flow(
        db_session, invite=invite, google_sub="sub-1", email="ana@example.com"
    )
    other = await make_google_flow(db_session, token="other-flow")

    with capture_logs() as logs:
        await create_account(
            db_session,
            clock,
            invite=invite.id,
            credential=GoogleCredential("sub-1", flow.id),
            email="ana@example.com",
            language=Language.EN,
            level=CefrLevel.A2,
            time_zone=None,
            ttl=TTL,
        )

    user = (await db_session.scalars(select(User))).one()
    assert (user.password_hash, user.google_sub, user.invite_id) == (None, "sub-1", invite.id)
    assert (await db_session.scalars(select(GoogleFlow.id))).all() == [other.id]
    assert await _used(db_session, invite.id) == 1
    assert logs[0]["method"] == "google"
    assert "ana@example.com" not in str(logs)
    assert "sub-1" not in str(logs)
