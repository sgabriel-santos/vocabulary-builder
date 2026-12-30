"""Ida, retorno e ligação do Google (RF-019 a RF-021, RN-022, RN-023; critérios 9 e 10)."""

from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from structlog.testing import capture_logs

from app.adapters.db.models import GoogleFlow, Invite, User, UserLanguage, UserSession
from app.application.accounts.errors import EmailTaken, InviteInvalid
from app.application.auth import google as google_uc
from app.application.auth.errors import (
    AccountSuspended,
    GoogleFlowExpired,
    InvalidCredentials,
)
from app.application.auth.google import (
    GoogleReturn,
    StartedFlow,
    finish_google_login,
    get_pending,
    link_google,
    signup_with_google,
    start_google_login,
)
from app.application.auth.login import login
from app.domain.auth import hash_token
from app.domain.enrichment import CefrLevel
from app.domain.google_login import GoogleOutcome, PendingStep, code_challenge
from app.domain.languages import Language
from app.ports.identity import GoogleIdentity, IdentityError
from tests.factories import make_google_flow, make_invite, make_user_session
from tests.fakes.clock import FakeClock
from tests.fakes.identity import FakeGoogleIdentity
from tests.fakes.password_hasher import FakePasswordHasher

NOW = datetime(2025, 12, 2, 12, tzinfo=UTC)
TTL = timedelta(days=60)
SUB = "google-sub"
EMAIL = "ana@example.com"
PASSWORD = "secret-123"
INVITE = "invite-token"
FLOW = "confirmed-flow"


@pytest.fixture(autouse=True)
def _fresh_logger(monkeypatch: pytest.MonkeyPatch) -> None:
    """O logger do módulo pode estar em cache do structlog, fora do alcance do `capture_logs`."""
    monkeypatch.setattr(google_uc, "logger", structlog.get_logger(google_uc.__name__))


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock(NOW)


@pytest.fixture
def google() -> FakeGoogleIdentity:
    return FakeGoogleIdentity(GoogleIdentity(sub=SUB, email=EMAIL))


async def _user(db: AsyncSession, **overrides: Any) -> User:
    values: dict[str, Any] = {
        "email": EMAIL,
        "password_hash": FakePasswordHasher().hash(PASSWORD),
        **overrides,
    }
    user = User(**values)
    db.add(user)
    await db.flush()
    return user


async def _start(
    db: AsyncSession, clock: FakeClock, google: FakeGoogleIdentity, **overrides: Any
) -> StartedFlow:
    values: dict[str, Any] = {"invite_token": None, "return_to": None, **overrides}
    return await start_google_login(db, clock, google, **values)


def _state(flow: StartedFlow) -> str:
    return parse_qs(urlsplit(flow.authorization_url).query)["state"][0]


async def _finish(
    db: AsyncSession,
    clock: FakeClock,
    google: FakeGoogleIdentity,
    flow: StartedFlow,
    **overrides: Any,
) -> GoogleReturn:
    values: dict[str, Any] = {
        "flow_token": flow.token,
        "state": _state(flow),
        "code": "code",
        "error": None,
        "ttl": TTL,
        **overrides,
    }
    return await finish_google_login(db, clock, google, **values)


async def _go(
    db: AsyncSession, clock: FakeClock, google: FakeGoogleIdentity, **start: Any
) -> GoogleReturn:
    return await _finish(db, clock, google, await _start(db, clock, google, **start))


async def _count(db: AsyncSession, model: type[Any]) -> int:
    return await db.scalar(select(func.count()).select_from(model)) or 0


async def _confirmed(db: AsyncSession, invite: Invite | None = None, **overrides: Any) -> None:
    values: dict[str, Any] = {
        "token": FLOW,
        "state": None,
        "invite": invite,
        "google_sub": SUB,
        "email": EMAIL,
        "expires_at": NOW + timedelta(minutes=30),
        **overrides,
    }
    await make_google_flow(db, **values)


async def _link(db: AsyncSession, clock: FakeClock, password: str = PASSWORD) -> Any:
    return await link_google(
        db, FakePasswordHasher(), clock, flow_token=FLOW, password=password, ttl=TTL
    )


async def _signup(db: AsyncSession, clock: FakeClock) -> Any:
    return await signup_with_google(
        db,
        clock,
        flow_token=FLOW,
        language=Language.KO,
        level=CefrLevel.B1,
        time_zone="America/Manaus",
        ttl=TTL,
    )


# --- Ida ---


async def test_start_stores_only_the_hash_and_sends_the_pkce_challenge(
    db_session: AsyncSession, clock: FakeClock, google: FakeGoogleIdentity
) -> None:
    invite = await make_invite(db_session)

    flow = await _start(db_session, clock, google, invite_token=INVITE, return_to="/words")

    row = (await db_session.scalars(select(GoogleFlow))).one()
    assert row.token_hash == hash_token(flow.token)
    assert (row.invite_id, row.return_to) == (invite.id, "/words")
    assert row.expires_at == NOW + timedelta(minutes=10)
    assert parse_qs(urlsplit(flow.authorization_url).query) == {
        "state": [row.state],
        "nonce": [row.nonce],
        "code_challenge": [code_challenge(row.code_verifier)],
    }


async def test_start_deletes_expired_flows_only(
    db_session: AsyncSession, clock: FakeClock, google: FakeGoogleIdentity
) -> None:
    await make_google_flow(db_session, token="old", expires_at=NOW)
    await make_google_flow(db_session, token="live", expires_at=NOW + timedelta(seconds=1))

    flow = await _start(db_session, clock, google)

    hashes = set(await db_session.scalars(select(GoogleFlow.token_hash)))
    assert hashes == {hash_token("live"), hash_token(flow.token)}


async def test_start_with_invalid_invite_creates_nothing(
    db_session: AsyncSession, clock: FakeClock, google: FakeGoogleIdentity
) -> None:
    with pytest.raises(InviteInvalid):
        await _start(db_session, clock, google, invite_token="unknown")
    assert await _count(db_session, GoogleFlow) == 0


# --- Retorno: tabela "Entrar com o Google" do FRD ---


async def test_linked_account_logs_in(
    db_session: AsyncSession, clock: FakeClock, google: FakeGoogleIdentity
) -> None:
    user = await _user(db_session, google_sub=SUB)

    flow = await _start(db_session, clock, google, return_to="/words")
    row = (await db_session.scalars(select(GoogleFlow))).one()
    result = await _finish(db_session, clock, google, flow)

    assert (result.outcome, result.return_to) == (GoogleOutcome.LOGGED_IN, "/words")
    assert result.session is not None
    session = (await db_session.scalars(select(UserSession))).one()
    assert (session.user_id, session.token_hash) == (user.id, hash_token(result.session.token))
    assert await _count(db_session, GoogleFlow) == 0
    [exchange] = google.exchanges
    assert (exchange.code_verifier, exchange.nonce) == (row.code_verifier, row.nonce)


async def test_changed_google_email_still_logs_in_and_keeps_the_account_email(
    db_session: AsyncSession, clock: FakeClock, google: FakeGoogleIdentity
) -> None:
    user = await _user(db_session, google_sub=SUB)
    google.result = GoogleIdentity(sub=SUB, email="new@example.com")

    result = await _go(db_session, clock, google)

    assert result.outcome is GoogleOutcome.LOGGED_IN
    await db_session.refresh(user)
    assert user.email == EMAIL


async def test_password_account_asks_to_link_without_opening_a_session(
    db_session: AsyncSession, clock: FakeClock, google: FakeGoogleIdentity
) -> None:
    user = await _user(db_session)
    flow = await _start(db_session, clock, google)

    result = await _finish(db_session, clock, google, flow)

    assert (result.outcome, result.session) == (GoogleOutcome.LINK, None)
    assert result.flow_token is not None
    assert result.flow_token != flow.token
    pending = await get_pending(db_session, clock, result.flow_token)
    assert (pending.step, pending.email) == (PendingStep.LINK, EMAIL)
    with pytest.raises(GoogleFlowExpired):  # o token de antes da confirmação não vale mais
        await get_pending(db_session, clock, flow.token)
    await db_session.refresh(user)
    assert user.google_sub is None
    assert await _count(db_session, UserSession) == 0


async def test_email_linked_to_another_google_is_refused(
    db_session: AsyncSession, clock: FakeClock, google: FakeGoogleIdentity
) -> None:
    user = await _user(db_session, google_sub="another-sub")
    await make_invite(db_session)

    with capture_logs() as logs:
        result = await _go(db_session, clock, google, invite_token=INVITE)

    assert result == GoogleReturn(GoogleOutcome.FAILED)
    assert logs == [
        {"event": "google_identity_conflict", "log_level": "warning", "user_id": str(user.id)},
        {
            "event": "google_login_failed",
            "log_level": "warning",
            "reason": "linked_to_another_google",
        },
    ]
    await db_session.refresh(user)
    assert user.google_sub == "another-sub"
    assert await _count(db_session, GoogleFlow) == 0


async def test_new_identity_with_invite_goes_to_step_2_without_creating_anything(
    db_session: AsyncSession, clock: FakeClock, google: FakeGoogleIdentity
) -> None:
    invite = await make_invite(db_session)

    result = await _go(db_session, clock, google, invite_token=INVITE)

    assert result.outcome is GoogleOutcome.SIGNUP
    pending = await get_pending(db_session, clock, result.flow_token)
    assert (pending.step, pending.email) == (PendingStep.SIGNUP, EMAIL)
    assert await _count(db_session, User) == 0
    await db_session.refresh(invite)
    assert invite.used_accounts == 0


async def test_invite_cancelled_during_the_trip(
    db_session: AsyncSession, clock: FakeClock, google: FakeGoogleIdentity
) -> None:
    invite = await make_invite(db_session)
    flow = await _start(db_session, clock, google, invite_token=INVITE)
    invite.cancelled_at = NOW
    await db_session.flush()

    result = await _finish(db_session, clock, google, flow)

    assert result == GoogleReturn(GoogleOutcome.INVITE_INVALID)
    assert await _count(db_session, GoogleFlow) == 0


async def test_new_identity_without_invite_creates_nothing(
    db_session: AsyncSession, clock: FakeClock, google: FakeGoogleIdentity
) -> None:
    result = await _go(db_session, clock, google)

    assert result == GoogleReturn(GoogleOutcome.NO_INVITE)
    assert await _count(db_session, User) == 0
    assert await _count(db_session, GoogleFlow) == 0


async def test_suspended_account_gets_no_session(
    db_session: AsyncSession, clock: FakeClock, google: FakeGoogleIdentity
) -> None:
    await _user(db_session, google_sub=SUB, suspended_at=NOW)

    result = await _go(db_session, clock, google)

    assert result == GoogleReturn(GoogleOutcome.SUSPENDED)
    assert await _count(db_session, UserSession) == 0


# --- Retorno: falhas ---


@pytest.mark.parametrize("state", ["other", "", None, "é"])
async def test_wrong_state_fails_and_keeps_the_flow_of_the_other_tab(
    db_session: AsyncSession, clock: FakeClock, google: FakeGoogleIdentity, state: str | None
) -> None:
    await _user(db_session, google_sub=SUB)
    flow = await _start(db_session, clock, google)

    result = await _finish(db_session, clock, google, flow, state=state)

    assert result == GoogleReturn(GoogleOutcome.FAILED, keep_flow=True)
    assert google.exchanges == []
    retried = await _finish(db_session, clock, google, flow)
    assert retried.outcome is GoogleOutcome.LOGGED_IN


async def test_of_two_tabs_the_last_one_wins(
    db_session: AsyncSession, clock: FakeClock, google: FakeGoogleIdentity
) -> None:
    await _user(db_session, google_sub=SUB)
    first = await _start(db_session, clock, google)
    last = await _start(db_session, clock, google)

    # O navegador só tem o cookie do último.
    stale = await _finish(db_session, clock, google, last, state=_state(first))
    result = await _finish(db_session, clock, google, last)

    assert (stale.outcome, result.outcome) == (GoogleOutcome.FAILED, GoogleOutcome.LOGGED_IN)


async def test_repeated_return_changes_nothing(
    db_session: AsyncSession, clock: FakeClock, google: FakeGoogleIdentity
) -> None:
    await _user(db_session)
    flow = await _start(db_session, clock, google)
    first = await _finish(db_session, clock, google, flow)

    with_old_cookie = await _finish(db_session, clock, google, flow)
    with_new_cookie = await _finish(db_session, clock, google, flow, flow_token=first.flow_token)

    failed = GoogleReturn(GoogleOutcome.FAILED, keep_flow=True)
    assert (with_old_cookie, with_new_cookie) == (failed, failed)
    assert len(google.exchanges) == 1
    pending = await get_pending(db_session, clock, first.flow_token)
    assert pending.step is PendingStep.LINK


async def test_expired_state_fails_and_deletes_the_flow(
    db_session: AsyncSession, clock: FakeClock, google: FakeGoogleIdentity
) -> None:
    await _user(db_session, google_sub=SUB)
    flow = await _start(db_session, clock, google)
    clock.advance(timedelta(minutes=10))

    result = await _finish(db_session, clock, google, flow)

    assert result == GoogleReturn(GoogleOutcome.FAILED)
    assert google.exchanges == []
    assert await _count(db_session, GoogleFlow) == 0


@pytest.mark.parametrize(
    ("overrides", "reason"),
    [
        ({"error": "access_denied", "code": None}, "cancelled"),
        ({"error": "secret-text", "code": None}, "provider_refused"),
        ({"code": None}, "provider_refused"),
    ],
)
async def test_refusal_from_google_logs_only_the_reason(
    db_session: AsyncSession,
    clock: FakeClock,
    google: FakeGoogleIdentity,
    overrides: dict[str, Any],
    reason: str,
) -> None:
    flow = await _start(db_session, clock, google)

    with capture_logs() as logs:
        result = await _finish(db_session, clock, google, flow, **overrides)

    assert result == GoogleReturn(GoogleOutcome.FAILED)
    assert logs == [{"event": "google_login_failed", "log_level": "warning", "reason": reason}]
    assert google.exchanges == []
    assert await _count(db_session, GoogleFlow) == 0


async def test_failed_exchange_discards_the_flow(
    db_session: AsyncSession, clock: FakeClock, google: FakeGoogleIdentity
) -> None:
    google.result = IdentityError("timeout")

    with capture_logs() as logs:
        result = await _go(db_session, clock, google)

    assert result == GoogleReturn(GoogleOutcome.FAILED)
    assert logs == [{"event": "google_login_failed", "log_level": "warning", "reason": "timeout"}]
    assert await _count(db_session, GoogleFlow) == 0


# --- Identidade confirmada ---


async def test_identity_expires_after_30_minutes(
    db_session: AsyncSession, clock: FakeClock, google: FakeGoogleIdentity
) -> None:
    await _user(db_session)
    token = (await _go(db_session, clock, google)).flow_token

    clock.advance(timedelta(minutes=30) - timedelta(seconds=1))
    assert (await get_pending(db_session, clock, token)).email == EMAIL
    clock.advance(timedelta(seconds=1))
    with pytest.raises(GoogleFlowExpired):
        await get_pending(db_session, clock, token)
    with pytest.raises(GoogleFlowExpired):
        await link_google(
            db_session, FakePasswordHasher(), clock, flow_token=token, password=PASSWORD, ttl=TTL
        )


async def test_unconfirmed_flow_is_not_an_identity(
    db_session: AsyncSession, clock: FakeClock, google: FakeGoogleIdentity
) -> None:
    await _user(db_session)
    flow = await _start(db_session, clock, google)

    for token in (flow.token, "unknown", "", None):
        with pytest.raises(GoogleFlowExpired):
            await get_pending(db_session, clock, token)


async def test_link_with_the_password_then_google_enters_directly(
    db_session: AsyncSession, clock: FakeClock, google: FakeGoogleIdentity
) -> None:
    user = await _user(db_session)
    await make_user_session(db_session, user)
    invite = await make_invite(db_session)
    await _confirmed(db_session, invite)

    await _link(db_session, clock)

    await db_session.refresh(user)
    await db_session.refresh(invite)
    assert (user.google_sub, user.email, invite.used_accounts) == (SUB, EMAIL, 0)
    assert await _count(db_session, UserSession) == 2  # a que já existia continua
    assert await _count(db_session, GoogleFlow) == 0
    assert (await _go(db_session, clock, google)).outcome is GoogleOutcome.LOGGED_IN
    # A senha continua valendo.
    await login(db_session, FakePasswordHasher(), clock, email=EMAIL, password=PASSWORD, ttl=TTL)


async def test_link_with_wrong_password_keeps_the_identity_for_another_try(
    db_session: AsyncSession, clock: FakeClock
) -> None:
    user = await _user(db_session)
    await _confirmed(db_session)

    with pytest.raises(InvalidCredentials):
        await _link(db_session, clock, password="wrong")

    await db_session.refresh(user)
    assert user.google_sub is None
    assert await _count(db_session, UserSession) == 0
    await _link(db_session, clock)


async def test_link_of_suspended_account_does_not_link(
    db_session: AsyncSession, clock: FakeClock
) -> None:
    user = await _user(db_session, suspended_at=NOW)
    await _confirmed(db_session)

    with pytest.raises(InvalidCredentials):  # a suspensão só aparece com a senha certa
        await _link(db_session, clock, password="wrong")
    with pytest.raises(AccountSuspended):
        await _link(db_session, clock)

    await db_session.refresh(user)
    assert user.google_sub is None
    assert await _count(db_session, UserSession) == 0


async def test_link_when_the_identity_went_to_another_account(
    db_session: AsyncSession, clock: FakeClock
) -> None:
    user = await _user(db_session)
    await _user(db_session, email="other@example.com", google_sub=SUB)
    await _confirmed(db_session)
    await db_session.commit()

    with pytest.raises(GoogleFlowExpired):
        await _link(db_session, clock)

    await db_session.refresh(user)
    assert user.google_sub is None


async def test_signup_with_google_creates_the_account_and_ends_the_flow(
    db_session: AsyncSession, clock: FakeClock, google: FakeGoogleIdentity
) -> None:
    invite = await make_invite(db_session)
    await _confirmed(db_session, invite)

    await _signup(db_session, clock)

    user = (await db_session.scalars(select(User))).one()
    assert (user.email, user.google_sub, user.password_hash) == (EMAIL, SUB, None)
    course = (await db_session.scalars(select(UserLanguage))).one()
    assert (course.language, course.cefr_level) == ("ko", "B1")
    await db_session.refresh(invite)
    assert invite.used_accounts == 1
    assert await _count(db_session, GoogleFlow) == 0
    assert (await _go(db_session, clock, google)).outcome is GoogleOutcome.LOGGED_IN
    with pytest.raises(InvalidCredentials):
        await login(
            db_session, FakePasswordHasher(), clock, email=EMAIL, password=PASSWORD, ttl=TTL
        )


async def test_signup_with_google_refusals(db_session: AsyncSession, clock: FakeClock) -> None:
    with pytest.raises(GoogleFlowExpired):
        await _signup(db_session, clock)

    invite = await make_invite(db_session, expires_at=NOW)
    await _confirmed(db_session, invite)
    with pytest.raises(InviteInvalid):
        await _signup(db_session, clock)


async def test_signup_with_google_never_takes_an_account_with_that_email(
    db_session: AsyncSession, clock: FakeClock
) -> None:
    invite = await make_invite(db_session)
    await _confirmed(db_session, invite)
    user = await _user(db_session)
    await db_session.commit()

    with pytest.raises(EmailTaken):
        await _signup(db_session, clock)

    await db_session.refresh(user)
    await db_session.refresh(invite)
    assert (user.google_sub, invite.used_accounts) == (None, 0)
    # O cadastro virou ligação: a tela pede a senha.
    assert (await get_pending(db_session, clock, FLOW)).step is PendingStep.LINK


async def test_signup_without_invite_is_refused(db_session: AsyncSession, clock: FakeClock) -> None:
    await _confirmed(db_session)

    with pytest.raises(InviteInvalid):
        await _signup(db_session, clock)
