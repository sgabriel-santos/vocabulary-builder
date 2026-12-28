"""Gasto com IA, limites e custo médio do enriquecimento (RN-009 a RN-011, RF-018)."""

import uuid
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import ColumnElement, and_, distinct, exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

from app.adapters.db.models import ProviderCallLog, ServiceLimits, User, UserSettings
from app.application.enrichment.errors import AiBlocked
from app.application.enrichment.settings import get_settings
from app.domain.ai_limits import DEFAULT_MONTHLY_COST_LIMIT, BudgetStatus
from app.domain.audio import month_start_utc
from app.domain.enrichment import DEFAULT_DAILY_COST_LIMIT, ProcessingOutcome, day_start_utc

AVG_COST_WINDOW = timedelta(days=30)
_COST_QUANTUM = Decimal("0.00000001")
_COMPLETED = (ProcessingOutcome.READY, ProcessingOutcome.UNRECOGNIZED)


def within_budget(user_id: InstrumentedAttribute[uuid.UUID], now: datetime) -> ColumnElement[bool]:
    """Filtro das filas: a consulta precisa fazer `outerjoin` com o `UserSettings` do usuário."""
    spent = (
        select(func.coalesce(func.sum(ProviderCallLog.estimated_cost_usd), 0))
        .where(
            ProviderCallLog.user_id == user_id,
            ProviderCallLog.created_at >= day_start_utc(now),
        )
        .scalar_subquery()
    )
    # Sem referência à linha da fila: o Postgres calcula uma vez por consulta.
    month_spent = (
        select(func.coalesce(func.sum(ProviderCallLog.estimated_cost_usd), 0))
        .where(ProviderCallLog.created_at >= month_start_utc(now))
        .scalar_subquery()
    )
    month_limit = select(ServiceLimits.monthly_cost_limit_usd).scalar_subquery()
    suspended = exists().where(User.id == user_id, User.suspended_at.is_not(None))
    return and_(
        spent < func.coalesce(UserSettings.daily_cost_limit_usd, DEFAULT_DAILY_COST_LIMIT),
        month_spent < func.coalesce(month_limit, DEFAULT_MONTHLY_COST_LIMIT),
        ~suspended,
    )


async def spent_today(db: AsyncSession, user_id: uuid.UUID, now: datetime) -> Decimal:
    """Soma das chamadas do dia de Brasília, inclusive as que falharam."""
    total = await db.scalar(
        select(func.sum(ProviderCallLog.estimated_cost_usd)).where(
            ProviderCallLog.user_id == user_id,
            ProviderCallLog.created_at >= day_start_utc(now),
        )
    )
    return total if total is not None else Decimal(0)


async def spent_this_month(db: AsyncSession, now: datetime) -> Decimal:
    """Soma de todas as contas no mês de Brasília (RN-010)."""
    total = await db.scalar(
        select(func.sum(ProviderCallLog.estimated_cost_usd)).where(
            ProviderCallLog.created_at >= month_start_utc(now)
        )
    )
    return total if total is not None else Decimal(0)


async def budget_status(db: AsyncSession, user_id: uuid.UUID, now: datetime) -> BudgetStatus:
    settings = await get_settings(db, user_id)
    month_limit = await db.scalar(select(ServiceLimits.monthly_cost_limit_usd))
    return BudgetStatus(
        spent=await spent_today(db, user_id, now),
        limit=settings.daily_cost_limit_usd,
        month_spent=await spent_this_month(db, now),
        month_limit=DEFAULT_MONTHLY_COST_LIMIT if month_limit is None else month_limit,
    )


async def limit_reached(db: AsyncSession, user_id: uuid.UUID, now: datetime) -> bool:
    return (await budget_status(db, user_id, now)).block is not None


async def ensure_budget(db: AsyncSession, user_id: uuid.UUID, now: datetime) -> None:
    """Pedidos manuais são recusados com um dos limites atingido (RN-011)."""
    budget = await budget_status(db, user_id, now)
    if budget.block is not None:
        raise AiBlocked(budget.block, budget.spent, budget.limit)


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
