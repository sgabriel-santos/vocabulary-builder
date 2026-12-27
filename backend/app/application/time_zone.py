"""Fuso informado pelo aparelho (RF-001, RN-002, RN-006)."""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import User
from app.domain.time_zones import DeviceKind, accepts_report, resolve_time_zone


@dataclass(frozen=True)
class TimeZoneReport:
    time_zone: str
    changed: bool


async def report_time_zone(
    db: AsyncSession, user_id: uuid.UUID, now: datetime, *, reported: str, device: DeviceKind
) -> TimeZoneReport:
    """Aplica a RN-002 e devolve o fuso efetivo da conta."""
    # FOR NO KEY UPDATE: um FOR UPDATE esperaria as inserções em andamento da conta (FKs).
    user = (
        await db.scalars(
            select(User)
            .where(User.id == user_id)
            .with_for_update(key_share=True)
            .execution_options(populate_existing=True)
        )
    ).one()
    before = resolve_time_zone(user.time_zone).key
    if not accepts_report(user.time_zone, reported, device):
        await db.commit()
        return TimeZoneReport(time_zone=before, changed=False)

    user.time_zone = reported
    changed = reported != before
    # Só a troca do fuso efetivo conta: sair de nulo para Brasília não custa o aviso do dia.
    if changed:
        user.time_zone_changed_at = now
    await db.commit()
    return TimeZoneReport(time_zone=reported, changed=changed)
