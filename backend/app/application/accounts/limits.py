"""Limites de gasto definidos pelo operador (RF-008, RF-010)."""

from decimal import Decimal, InvalidOperation

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import ServiceLimits, UserSettings
from app.application.accounts.errors import InvalidCostLimit
from app.application.accounts.lookup import find_account
from app.domain.ai_limits import MONTHLY_COST_LIMIT_MAX
from app.domain.enrichment import DAILY_COST_LIMIT_MAX
from app.ports.clock import Clock


def _parse(value: str, maximum: Decimal) -> Decimal:
    try:
        amount = Decimal(value.strip())
    except InvalidOperation:
        raise InvalidCostLimit(maximum) from None
    # A faixa vem antes: `quantize` estoura com expoentes enormes.
    if not amount.is_finite() or not 0 <= amount <= maximum:
        raise InvalidCostLimit(maximum)
    if amount != amount.quantize(Decimal("0.01")):
        raise InvalidCostLimit(maximum)
    return amount.quantize(Decimal("0.01"))


async def set_account_limit(db: AsyncSession, clock: Clock, email: str, value: str) -> Decimal:
    amount = _parse(value, DAILY_COST_LIMIT_MAX)
    user = await find_account(db, email)
    values = {"daily_cost_limit_usd": amount, "updated_at": clock.now()}
    await db.execute(
        insert(UserSettings)
        .values(user_id=user.id, **values)
        .on_conflict_do_update(index_elements=[UserSettings.user_id], set_=values)
    )
    await db.commit()
    return amount


async def set_global_limit(db: AsyncSession, clock: Clock, value: str) -> Decimal:
    amount = _parse(value, MONTHLY_COST_LIMIT_MAX)
    values = {"monthly_cost_limit_usd": amount, "updated_at": clock.now()}
    await db.execute(
        insert(ServiceLimits)
        .values(id=1, **values)
        .on_conflict_do_update(index_elements=[ServiceLimits.id], set_=values)
    )
    await db.commit()
    return amount
