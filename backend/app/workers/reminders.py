"""Tarefa dos lembretes no processo do worker, fora das filas de IA (RN-016, ADR 0021)."""

import asyncio
import contextlib

import structlog

from app.adapters.push.web_push import vapid_keys_match
from app.application.reminders.dispatch import ReminderDispatcher
from app.application.session import SessionFactory
from app.core.config import Settings
from app.core.container import get_clock, get_push_sender

logger = structlog.get_logger(__name__)

TICK_SECONDS = 30.0


async def run_reminders(
    dispatcher: ReminderDispatcher, *, stop: asyncio.Event, tick_seconds: float = TICK_SECONDS
) -> None:
    """Roda até `stop` ser ligado; o envio em curso termina antes de sair."""
    logger.info("reminders_started")
    while not stop.is_set():
        try:
            await dispatcher.tick()
        except Exception:
            logger.exception("reminder_iteration_failed")
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=tick_seconds)
    logger.info("reminders_stopped")


def start_reminders(
    settings: Settings, session_factory: SessionFactory, *, stop: asyncio.Event
) -> asyncio.Task[None] | None:
    """None sem um par de chaves VAPID válido: nada é enviado e as filas seguem."""
    sender = get_push_sender(settings)
    if sender is None or settings.vapid_private_key is None or settings.vapid_public_key is None:
        logger.warning("vapid_keys_missing", detail="reminders are not sent")
        return None
    private_key = settings.vapid_private_key.get_secret_value()
    if not vapid_keys_match(private_key, settings.vapid_public_key):
        logger.error("vapid_keys_mismatch", detail="reminders are not sent")
        return None
    dispatcher = ReminderDispatcher(session_factory, sender, get_clock())
    return asyncio.create_task(run_reminders(dispatcher, stop=stop))
