"""Situação dos lembretes de uma conta e aviso de teste, para a CLI. Nada é gravado."""

from dataclasses import dataclass, field
from datetime import datetime, time
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import (
    PushDevice,
    ReminderPreferences,
    ReminderSlot,
    StudyDay,
    User,
    UserSession,
)
from app.domain.auth import normalize_email
from app.domain.push import PushResult, PushTarget
from app.domain.reminder_texts import PushMessage
from app.domain.time_zones import local_date, resolve_time_zone
from app.ports.push import PushSender

TEST_MESSAGE = PushMessage(
    "Teste do Nexo", "Se você está lendo isto, os avisos funcionam.", "/review"
)
_TTL_SECONDS = 600


@dataclass(frozen=True)
class ReminderDiagnosis:
    enabled: bool
    reminder_time: time | None  # None = nunca mexeu nos lembretes
    schedule_updated_at: datetime | None
    studied_today: bool
    time_zone: ZoneInfo
    slots_today: list[tuple[str, str | None]]  # (horário, tipo); tipo None = decidido não avisar
    targets: list[PushTarget] = field(repr=False)


async def diagnose_reminders(
    db: AsyncSession, email: str, now: datetime
) -> ReminderDiagnosis | None:
    """None se a conta não existe."""
    account = (
        await db.execute(
            select(User.id, User.time_zone).where(User.email == normalize_email(email))
        )
    ).one_or_none()
    if account is None:
        return None
    user_id, zone = account
    tz = resolve_time_zone(zone)
    today = local_date(now, tz)
    preferences = await db.get(ReminderPreferences, user_id)
    studied = await db.scalar(
        select(StudyDay.day).where(StudyDay.user_id == user_id, StudyDay.day == today)
    )
    slots = await db.execute(
        select(ReminderSlot.slot, ReminderSlot.kind)
        .where(ReminderSlot.user_id == user_id, ReminderSlot.day == today)
        .order_by(ReminderSlot.created_at)
    )
    devices = await db.scalars(
        select(PushDevice)
        .join(UserSession, UserSession.id == PushDevice.session_id)
        .where(UserSession.user_id == user_id)
        .order_by(PushDevice.created_at, PushDevice.session_id)
    )
    return ReminderDiagnosis(
        enabled=preferences is not None and preferences.enabled,
        reminder_time=preferences.reminder_time if preferences else None,
        schedule_updated_at=preferences.schedule_updated_at if preferences else None,
        studied_today=studied is not None,
        time_zone=tz,
        slots_today=[(slot, kind) for slot, kind in slots],
        targets=[PushTarget(row.endpoint, row.p256dh, row.auth) for row in devices],
    )


async def send_test_push(sender: PushSender, targets: list[PushTarget]) -> list[PushResult]:
    """Um envio por aparelho, sem nova tentativa e sem apagar registros vencidos."""
    return [await sender.send(target, TEST_MESSAGE, _TTL_SECONDS) for target in targets]
