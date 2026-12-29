"""Decisão, reserva e envio dos avisos (RN-001, RN-002, RN-013 a RN-015).

As novas tentativas vivem só na memória: reiniciar o worker perde a tentativa, não duplica.
"""

import uuid
from dataclasses import dataclass, replace
from datetime import date, datetime

import structlog
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import (
    PushDevice,
    ReminderPreferences,
    ReminderSlot,
    StudyDay,
    User,
    UserSession,
)
from app.application.reminders.state import load_account_state
from app.application.session import SessionFactory
from app.domain.push import PushOutcome, PushTarget, retry_delay, service_host
from app.domain.reminder_texts import TEXTS, PushMessage, pick_variant, render
from app.domain.reminders import (
    Notice,
    ReminderSchedule,
    Slot,
    SlotWindow,
    decide,
    due_slots,
    retry_deadline,
    validity,
)
from app.domain.time_zones import local_date, resolve_time_zone
from app.ports.clock import Clock
from app.ports.push import PushSender

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class _Device:
    session_id: uuid.UUID
    target: PushTarget


@dataclass(frozen=True)
class _Delivery:
    """Um aviso reservado a caminho de um aparelho."""

    user_id: uuid.UUID
    day: date
    slot: Slot
    kind: str
    message: PushMessage
    valid_until: datetime
    deadline: datetime  # última hora para uma nova tentativa
    device: _Device

    @property
    def log_fields(self) -> dict[str, str]:
        return {
            "user_id": str(self.user_id),
            "slot": self.slot.value,
            "kind": self.kind,
            "service": service_host(self.device.target.endpoint),
        }


class ReminderDispatcher:
    def __init__(self, session_factory: SessionFactory, sender: PushSender, clock: Clock) -> None:
        self._sessions = session_factory
        self._sender = sender
        self._clock = clock
        self._retries: list[tuple[datetime, _Delivery]] = []

    async def tick(self) -> None:
        await self._retry_due()
        for user_id, prefs in await self._enabled_preferences():
            for window in due_slots(prefs, self._clock.now()):
                try:
                    await self._process(user_id, window.slot)
                except Exception:
                    logger.exception("reminder_failed", user_id=str(user_id), slot=window.slot)

    async def _enabled_preferences(self) -> list[tuple[uuid.UUID, ReminderSchedule]]:
        async with self._sessions() as db:
            return await _load_schedules(db)

    async def _process(self, user_id: uuid.UUID, slot: Slot) -> None:
        now = self._clock.now()
        async with self._sessions() as db:
            # Relidas aqui: os envios das contas anteriores podem ter demorado.
            schedules = await _load_schedules(db, user_id)
            if not schedules:
                return
            ((_, prefs),) = schedules
            window = _find_window(prefs, slot, now)
            if window is None:
                return
            today = local_date(window.at, prefs.time_zone)
            if await _slot_exists(db, user_id, today, window.slot):
                return
            state = await load_account_state(db, user_id, prefs, now)
            devices = await _load_devices(db, user_id)
            # Sem aparelho a linha é gravada assim mesmo: ativar depois não dispara o atrasado.
            notice = decide(window.slot, prefs.reminder_time, state) if devices else None
            variant = None
            if notice is not None:
                variant = pick_variant(
                    len(TEXTS[notice.text_key]), await _last_used(db, user_id, notice.text_key)
                )
            claimed = await claim_slot(
                db, user_id, today, window.slot, notice, variant, created_at=now
            )
            await db.commit()  # a reserva precede qualquer envio (RN-015)
        if not claimed or notice is None or variant is None:
            return
        message = render(notice, state, variant)
        valid_until = validity(window.slot, notice.kind, today, prefs.time_zone)
        for device in devices:
            await self._send(
                _Delivery(
                    user_id=user_id,
                    day=today,
                    slot=window.slot,
                    kind=notice.kind.value,
                    message=message,
                    valid_until=valid_until,
                    deadline=retry_deadline(window.at, valid_until),
                    device=device,
                )
            )

    async def _retry_due(self) -> None:
        now = self._clock.now()
        due = [delivery for at, delivery in self._retries if at <= now]
        self._retries = [item for item in self._retries if item[0] > now]
        for delivery in due:
            try:
                await self._retry(delivery)
            except Exception as exc:
                _log_send_failure(delivery, exc)

    async def _retry(self, delivery: _Delivery) -> None:
        if self._clock.now() >= delivery.deadline:
            logger.info("reminder_dropped", reason="expired", **delivery.log_fields)
            return
        async with self._sessions() as db:
            device = await _still_wanted(db, delivery)
        if device is None:
            logger.info("reminder_dropped", reason="cancelled", **delivery.log_fields)
            return
        await self._send(replace(delivery, device=device))

    async def _send(self, delivery: _Delivery) -> None:
        # Uma falha num aparelho não pode impedir os demais.
        try:
            await self._deliver(delivery)
        except Exception as exc:
            _log_send_failure(delivery, exc)

    async def _deliver(self, delivery: _Delivery) -> None:
        ttl = int((delivery.valid_until - self._clock.now()).total_seconds())
        if ttl <= 0:
            logger.info("reminder_dropped", reason="expired", **delivery.log_fields)
            return
        result = await self._sender.send(delivery.device.target, delivery.message, ttl)
        fields = {
            **delivery.log_fields,
            "status_code": result.status_code,
            "latency_ms": result.latency_ms,
        }
        match result.outcome:
            case PushOutcome.ACCEPTED:
                logger.info("reminder_sent", **fields)
            case PushOutcome.GONE:
                await self._forget(delivery.device)
                logger.info("reminder_device_gone", **fields)
            case PushOutcome.RETRY:
                retry_at = self._clock.now() + retry_delay(result.retry_after)
                if retry_at < delivery.deadline:
                    self._retries.append((retry_at, delivery))
                    logger.info("reminder_retry_scheduled", **fields)
                else:
                    logger.warning("reminder_dropped", reason="no_time_to_retry", **fields)
            case PushOutcome.UNCERTAIN:
                logger.warning("reminder_uncertain", **fields)
            case PushOutcome.REJECTED:
                logger.error("reminder_rejected", **fields)

    async def _forget(self, device: _Device) -> None:
        async with self._sessions() as db:
            # Com o endpoint no filtro, um registro renovado durante o envio sobrevive.
            await db.execute(
                delete(PushDevice).where(
                    PushDevice.session_id == device.session_id,
                    PushDevice.endpoint == device.target.endpoint,
                )
            )
            await db.commit()


async def _load_schedules(
    db: AsyncSession, user_id: uuid.UUID | None = None
) -> list[tuple[uuid.UUID, ReminderSchedule]]:
    """Horários das contas ativas com os lembretes ligados: todas ou só `user_id`."""
    query = (
        select(
            ReminderPreferences.user_id,
            ReminderPreferences.reminder_time,
            ReminderPreferences.activated_at,
            ReminderPreferences.schedule_updated_at,
            User.time_zone,
            User.time_zone_changed_at,
        )
        .join(User, User.id == ReminderPreferences.user_id)
        .where(ReminderPreferences.enabled, User.suspended_at.is_(None))
        .order_by(ReminderPreferences.user_id)
    )
    if user_id is not None:
        query = query.where(ReminderPreferences.user_id == user_id)
    schedules: list[tuple[uuid.UUID, ReminderSchedule]] = []
    for owner, reminder_time, activated_at, updated_at, zone, zone_changed_at in await db.execute(
        query
    ):
        # O banco já exige as duas datas em quem está ligado; o filtro é para o tipo.
        if activated_at is None or updated_at is None:
            continue
        prefs = ReminderSchedule(
            reminder_time, activated_at, updated_at, resolve_time_zone(zone), zone_changed_at
        )
        schedules.append((owner, prefs))
    return schedules


def _find_window(prefs: ReminderSchedule, slot: Slot, now: datetime) -> SlotWindow | None:
    return next((window for window in due_slots(prefs, now) if window.slot is slot), None)


def _log_send_failure(delivery: _Delivery, exc: Exception) -> None:
    # Sem traceback: os parâmetros do SQL levariam o endereço do aparelho para o log.
    logger.error("reminder_send_failed", error=type(exc).__name__, **delivery.log_fields)


async def claim_slot(
    db: AsyncSession,
    user_id: uuid.UUID,
    day: date,
    slot: Slot,
    notice: Notice | None,
    variant: int | None,
    *,
    created_at: datetime,
) -> bool:
    """Grava a decisão do horário; False se outro processo já decidiu. Não faz commit."""
    claimed = await db.scalar(
        insert(ReminderSlot)
        .values(
            user_id=user_id,
            day=day,
            slot=slot.value,
            kind=None if notice is None else notice.kind.value,
            text_key=None if notice is None else notice.text_key,
            variant=variant,
            created_at=created_at,
        )
        .on_conflict_do_nothing()
        .returning(ReminderSlot.id)
    )
    return claimed is not None


async def skip_due_slots(db: AsyncSession, user_id: uuid.UUID, now: datetime) -> None:
    """Decide não avisar nos horários já vencidos de hoje. Não faz commit."""
    for _, prefs in await _load_schedules(db, user_id):
        for window in due_slots(prefs, now):
            today = local_date(window.at, prefs.time_zone)
            await claim_slot(db, user_id, today, window.slot, None, None, created_at=now)


async def _slot_exists(db: AsyncSession, user_id: uuid.UUID, day: date, slot: Slot) -> bool:
    found = await db.scalar(
        select(ReminderSlot.id).where(
            ReminderSlot.user_id == user_id,
            ReminderSlot.day == day,
            ReminderSlot.slot == slot.value,
        )
    )
    return found is not None


async def _last_used(db: AsyncSession, user_id: uuid.UUID, text_key: str) -> dict[int, date]:
    rows = await db.execute(
        select(ReminderSlot.variant, func.max(ReminderSlot.day))
        .where(ReminderSlot.user_id == user_id, ReminderSlot.text_key == text_key)
        .group_by(ReminderSlot.variant)
    )
    return {variant: day for variant, day in rows if variant is not None}


async def _load_devices(db: AsyncSession, user_id: uuid.UUID) -> list[_Device]:
    rows = await db.scalars(
        select(PushDevice)
        .join(UserSession, UserSession.id == PushDevice.session_id)
        .where(UserSession.user_id == user_id)
        .order_by(PushDevice.created_at, PushDevice.session_id)
    )
    return [_device(row) for row in rows]


def _device(row: PushDevice) -> _Device:
    return _Device(row.session_id, PushTarget(row.endpoint, row.p256dh, row.auth))


async def _still_wanted(db: AsyncSession, delivery: _Delivery) -> _Device | None:
    """O aparelho, se o aviso ainda deve chegar a ele: ligado, dia não estudado, mesma conta."""
    enabled = await db.scalar(
        select(ReminderPreferences.enabled).where(ReminderPreferences.user_id == delivery.user_id)
    )
    studied = await db.scalar(
        select(StudyDay.day).where(
            StudyDay.user_id == delivery.user_id, StudyDay.day == delivery.day
        )
    )
    if not enabled or studied is not None:
        return None
    row = await db.scalar(
        select(PushDevice)
        .join(UserSession, UserSession.id == PushDevice.session_id)
        .where(
            UserSession.user_id == delivery.user_id,
            PushDevice.session_id == delivery.device.session_id,
            PushDevice.endpoint == delivery.device.target.endpoint,
        )
        .execution_options(populate_existing=True)
    )
    return None if row is None else _device(row)
