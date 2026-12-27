"""Lembretes da conta: estado, ofertas, preferências e registro do aparelho (RF-003, RF-010)."""

import uuid
from dataclasses import dataclass
from datetime import datetime, time
from typing import Literal
from zoneinfo import ZoneInfo

import structlog
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import PushDevice, ReminderPreferences, StudyDay, Term
from app.domain.progress import summarize_streak
from app.domain.push import InvalidPushTarget, PushTarget, service_host, validate_push_target
from app.domain.reminders import (
    DEFAULT_REMINDER_TIME,
    OfferKind,
    ReminderStatus,
    offer_for,
    reminder_status,
)
from app.domain.time_zones import local_date

logger = structlog.get_logger(__name__)

_LOGGED_HOST_MAX = 255


class DeviceRegistrationFailed(RuntimeError):
    """Substitui o erro do banco, que traria o endereço do aparelho na mensagem."""


@dataclass(frozen=True)
class ReminderView:
    status: ReminderStatus
    reminder_time: str
    offer: OfferKind | None
    first_word_available: bool
    next_reminder: Literal["today", "tomorrow"]
    time_zone: str


@dataclass(frozen=True)
class ReminderChoice:
    """O que as configurações mostram."""

    enabled: bool
    reminder_time: str


def _format_time(moment: time) -> str:
    return moment.strftime("%H:%M")


async def get_reminder_choice(db: AsyncSession, user_id: uuid.UUID) -> ReminderChoice:
    row = await _load(db, user_id)
    if row is None:
        return ReminderChoice(False, _format_time(DEFAULT_REMINDER_TIME))
    return ReminderChoice(row.enabled, _format_time(row.reminder_time))


async def get_reminders(
    db: AsyncSession, user_id: uuid.UUID, now: datetime, tz: ZoneInfo
) -> ReminderView:
    row = await _load(db, user_id)
    status = ReminderStatus.NEVER
    reminder_time = DEFAULT_REMINDER_TIME
    offers_count = 0
    last_offer_at = None
    if row is not None:
        status = reminder_status(enabled=row.enabled, activated_at=row.activated_at)
        reminder_time = row.reminder_time
        offers_count = row.offers_count
        last_offer_at = row.last_offer_at
    today = local_date(now, tz)
    days = set(await db.scalars(select(StudyDay.day).where(StudyDay.user_id == user_id)))
    has_terms = await db.scalar(select(Term.id).where(Term.user_id == user_id).limit(1))
    return ReminderView(
        status=status,
        reminder_time=_format_time(reminder_time),
        offer=offer_for(
            status, offers_count, last_offer_at, summarize_streak(days, today).current, now, tz
        ),
        first_word_available=has_terms is None and not days,
        next_reminder="today" if now.astimezone(tz).time() < reminder_time else "tomorrow",
        time_zone=tz.key,
    )


async def save_preferences(
    db: AsyncSession,
    user_id: uuid.UUID,
    now: datetime,
    *,
    enabled: bool | None = None,
    reminder_time: time | None = None,
) -> None:
    """`None` mantém o valor salvo. Não faz commit."""
    if enabled is None and reminder_time is None:
        return
    await _ensure_row(db, user_id)
    row = (
        await db.scalars(
            select(ReminderPreferences)
            .where(ReminderPreferences.user_id == user_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).one()
    changed = False
    if reminder_time is not None and reminder_time != row.reminder_time:
        row.reminder_time = reminder_time
        row.schedule_updated_at = now
        changed = True
    if enabled is not None and enabled != row.enabled:
        row.enabled = enabled
        if enabled:
            # Religar reinicia a contagem da primeira palavra e da volta (RN-004, RN-007).
            row.activated_at = now
            row.schedule_updated_at = now
        changed = True
    if changed:
        row.updated_at = now
        await db.flush()


async def record_offer(
    db: AsyncSession, user_id: uuid.UUID, offer: OfferKind, now: datetime, tz: ZoneInfo
) -> ReminderView:
    """Só a próxima oferta soma; repetida ou fora de ordem não muda nada."""
    await _ensure_row(db, user_id)
    previous = 0 if offer is OfferKind.FIRST else 1
    await db.execute(
        update(ReminderPreferences)
        .where(
            ReminderPreferences.user_id == user_id,
            ReminderPreferences.offers_count == previous,
        )
        .values(offers_count=previous + 1, last_offer_at=now, updated_at=now)
    )
    await db.commit()
    return await get_reminders(db, user_id, now, tz)


async def register_device(
    db: AsyncSession,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    now: datetime,
    tz: ZoneInfo,
    *,
    endpoint: str,
    p256dh: str,
    auth: str,
    activate: bool,
) -> ReminderView:
    try:
        target = validate_push_target(endpoint, p256dh, auth)
    except InvalidPushTarget as exc:
        logger.warning("push_subscription_rejected", field=str(exc), service=_safe_host(endpoint))
        raise
    try:
        await _store_device(db, session_id, target)
    except SQLAlchemyError as exc:
        raise DeviceRegistrationFailed(type(exc).__name__) from None
    if activate:
        await save_preferences(db, user_id, now, enabled=True)
    await db.commit()
    return await get_reminders(db, user_id, now, tz)


async def _store_device(db: AsyncSession, session_id: uuid.UUID, target: PushTarget) -> None:
    # Serializa registros do mesmo endereço: a unicidade nunca estoura entre duas sessões.
    await db.execute(select(func.pg_advisory_xact_lock(func.hashtext(target.endpoint))))
    # O aparelho passa a ser só desta conta (RN-013).
    await db.execute(
        delete(PushDevice).where(
            PushDevice.endpoint == target.endpoint, PushDevice.session_id != session_id
        )
    )
    values = {"endpoint": target.endpoint, "p256dh": target.p256dh, "auth": target.auth}
    await db.execute(
        insert(PushDevice)
        .values(session_id=session_id, **values)
        .on_conflict_do_update(index_elements=["session_id"], set_=values)
    )


async def _load(db: AsyncSession, user_id: uuid.UUID) -> ReminderPreferences | None:
    row: ReminderPreferences | None = await db.scalar(
        select(ReminderPreferences)
        .where(ReminderPreferences.user_id == user_id)
        .execution_options(populate_existing=True)
    )
    return row


async def _ensure_row(db: AsyncSession, user_id: uuid.UUID) -> None:
    await db.execute(insert(ReminderPreferences).values(user_id=user_id).on_conflict_do_nothing())


def _safe_host(endpoint: str) -> str:
    try:
        return service_host(endpoint)[:_LOGGED_HOST_MAX]
    except ValueError:
        return ""
