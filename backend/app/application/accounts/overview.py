"""Contas, limites e gastos para o operador (RF-011)."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import ProviderCallLog, ServiceLimits, User, UserSettings
from app.application.enrichment.budget import spent_this_month
from app.domain.ai_limits import DEFAULT_MONTHLY_COST_LIMIT
from app.domain.audio import month_start_utc
from app.domain.enrichment import DEFAULT_DAILY_COST_LIMIT, day_start_utc


@dataclass(frozen=True)
class AccountRow:
    email: str
    suspended: bool
    daily_limit: Decimal
    spent_today: Decimal
    spent_month: Decimal


@dataclass(frozen=True)
class AccountsOverview:
    accounts: list[AccountRow]
    month_spent: Decimal
    month_limit: Decimal


async def accounts_overview(db: AsyncSession, now: datetime) -> AccountsOverview:
    month_start = month_start_utc(now)
    spending = (
        select(
            ProviderCallLog.user_id,
            func.sum(ProviderCallLog.estimated_cost_usd)
            .filter(ProviderCallLog.created_at >= day_start_utc(now))
            .label("today"),
            func.sum(ProviderCallLog.estimated_cost_usd).label("month"),
        )
        .where(ProviderCallLog.created_at >= month_start)
        .group_by(ProviderCallLog.user_id)
        .subquery()
    )
    rows = await db.execute(
        select(
            User.email,
            User.suspended_at,
            func.coalesce(UserSettings.daily_cost_limit_usd, DEFAULT_DAILY_COST_LIMIT),
            func.coalesce(spending.c.today, 0),
            func.coalesce(spending.c.month, 0),
        )
        .outerjoin(UserSettings, UserSettings.user_id == User.id)
        .outerjoin(spending, spending.c.user_id == User.id)
        .order_by(User.email)
    )
    accounts = [
        AccountRow(email, suspended_at is not None, limit, today, month)
        for email, suspended_at, limit, today, month in rows
    ]
    month_limit = await db.scalar(select(ServiceLimits.monthly_cost_limit_usd))
    return AccountsOverview(
        accounts=accounts,
        month_spent=await spent_this_month(db, now),
        month_limit=DEFAULT_MONTHLY_COST_LIMIT if month_limit is None else month_limit,
    )
