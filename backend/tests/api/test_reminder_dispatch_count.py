"""A quantidade de cartões do aviso é a mesma que o app mostra (RN-005)."""

from datetime import datetime, time, timedelta

from httpx import AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import User, UserLanguage
from app.application.reminders.dispatch import ReminderDispatcher
from app.domain.enrichment import BUSINESS_TZ
from tests.factories import (
    make_card,
    make_enrichment,
    make_push_device,
    make_reminder_preferences,
    make_review_log,
    make_term,
    make_user_session,
    single_session_factory,
)
from tests.fakes.clock import FakeClock
from tests.fakes.push import FakePushSender


async def test_notice_count_matches_review_session(
    auth_client: AsyncClient, db_session: AsyncSession, fake_clock: FakeClock, user: User
) -> None:
    now = datetime.combine(fake_clock.now().date(), time(19), tzinfo=BUSINESS_TZ)
    yesterday = now - timedelta(days=1)
    await db_session.execute(
        update(UserLanguage).where(UserLanguage.user_id == user.id).values(new_cards_per_day=3)
    )
    cards = []
    for i in range(6):
        term = await make_term(db_session, user, f"word {i}", created_at=yesterday)
        await make_enrichment(db_session, term)
        cards.append(await make_card(db_session, term))
    # Parte da meta já feita. Sem dia estudado, para o aviso sair mesmo assim.
    await make_review_log(db_session, cards[0], now - timedelta(hours=1), was_new=True)
    await make_reminder_preferences(
        db_session, user, activated_at=yesterday, schedule_updated_at=yesterday
    )
    await make_push_device(db_session, await make_user_session(db_session, user))
    fake_clock.advance(now - fake_clock.now())
    sender = FakePushSender()

    await ReminderDispatcher(single_session_factory(db_session), sender, fake_clock).tick()
    response = await auth_client.get("/api/v1/review/session")

    remaining = response.json()["summary"]["goal"]["remaining"]
    assert 0 < remaining < 6
    (push,) = sender.sent
    assert push.message.title.startswith(f"{remaining} cartões")
