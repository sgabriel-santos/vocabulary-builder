"""Suspender e reativar contas (RF-012, RN-012). Nada é apagado além das sessões."""

import uuid

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import UserSession
from app.application.accounts.lookup import find_account
from app.ports.clock import Clock


async def suspend_account(db: AsyncSession, clock: Clock, email: str) -> bool:
    """False se a conta já estava suspensa; a data original é mantida."""
    user = await find_account(db, email, for_update=True)
    changed = user.suspended_at is None
    if changed:
        user.suspended_at = clock.now()
    # Leva junto, em cascata, os aparelhos dos lembretes.
    await _end_sessions(db, user.id)
    await db.commit()
    return changed


async def reactivate_account(db: AsyncSession, email: str) -> bool:
    """False se a conta já estava ativa; nesse caso as sessões dela continuam."""
    user = await find_account(db, email, for_update=True)
    changed = user.suspended_at is not None
    if changed:
        user.suspended_at = None
        # Sessões que um login simultâneo à suspensão tenha criado.
        await _end_sessions(db, user.id)
    await db.commit()
    return changed


async def _end_sessions(db: AsyncSession, user_id: uuid.UUID) -> None:
    await db.execute(delete(UserSession).where(UserSession.user_id == user_id))
