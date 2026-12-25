"""Gasto diário e custo médio do enriquecimento (RN-014, RN-016, RF-018)."""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import ColumnElement, distinct, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

from app.adapters.db.models import ProviderCallLog, UserSettings
from app.application.enrichment.settings import get_settings
from app.domain.enrichment import DEFAULT_DAILY_COST_LIMIT, ProcessingOutcome, day_start_utc

AVG_COST_WINDOW = timedelta(days=30)
_COST_QUANTUM = Decimal("0.00000001")
_COMPLETED = (ProcessingOutcome.READY, ProcessingOutcome.UNRECOGNIZED)


@dataclass(frozen=True)
class BudgetStatus:
    spent: Decimal
    limit: Decimal

    @property
    def reached(self) -> bool:
        # Limite zero pausa tudo; limite abaixo do gasto pausa até amanhã (RN-014, RN-015).
        return self.spent >= self.limit


def within_daily_budget(
    user_id: InstrumentedAttribute[uuid.UUID], now: datetime
) -> ColumnElement[bool]:
    """Filtro das filas: a consulta precisa fazer `outerjoin` com o `UserSettings` do usuário."""
    spent = (
        select(func.coalesce(func.sum(ProviderCallLog.estimated_cost_usd), 0))
        .where(
            ProviderCallLog.user_id == user_id,
            ProviderCallLog.created_at >= day_start_utc(now),
        )
        .scalar_subquery()
    )
    return spent < func.coalesce(UserSettings.daily_cost_limit_usd, DEFAULT_DAILY_COST_LIMIT)


async def spent_today(db: AsyncSession, user_id: uuid.UUID, now: datetime) -> Decimal:
    """Soma das chamadas do dia de Brasília, inclusive as que falharam."""
    total = await db.scalar(
        select(func.sum(ProviderCallLog.estimated_cost_usd)).where(
            ProviderCallLog.user_id == user_id,
            ProviderCallLog.created_at >= day_start_utc(now),
        )
    )
    return total if total is not None else Decimal(0)


async def budget_status(db: AsyncSession, user_id: uuid.UUID, now: datetime) -> BudgetStatus:
    settings = await get_settings(db, user_id)
    return BudgetStatus(
        spent=await spent_today(db, user_id, now), limit=settings.daily_cost_limit_usd
    )


async def limit_reached(db: AsyncSession, user_id: uuid.UUID, now: datetime) -> bool:
    return (await budget_status(db, user_id, now)).reached


async def avg_cost_per_term(db: AsyncSession, user_id: uuid.UUID, now: datetime) -> Decimal | None:
    """Custo médio por processamento concluído nos últimos 30 dias, com as tentativas anteriores.

    Processamentos que terminaram em `failed` não entram.
    """
    total, processings = (
        await db.execute(
            select(
                func.sum(ProviderCallLog.estimated_cost_usd),
                func.count(distinct(ProviderCallLog.processing_id)),
            ).where(
                ProviderCallLog.user_id == user_id,
                ProviderCallLog.created_at >= now - AVG_COST_WINDOW,
                ProviderCallLog.processing_outcome.in_(_COMPLETED),
            )
        )
    ).one()
    if not processings:
        return None
    return (Decimal(total) / processings).quantize(_COST_QUANTUM)
