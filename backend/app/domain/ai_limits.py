"""Limites de gasto com IA: o da pessoa, por dia, e o global, por mês (RN-009 a RN-011)."""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

DEFAULT_MONTHLY_COST_LIMIT = Decimal("20.00")
# Teto da coluna `Numeric(8, 2)`.
MONTHLY_COST_LIMIT_MAX = Decimal("999999.99")


class AiBlock(StrEnum):
    DAILY_LIMIT = "daily_limit"
    # Limite global atingido, ou limite zero da pessoa: não volta sozinha amanhã.
    PAUSED = "paused"


@dataclass(frozen=True)
class BudgetStatus:
    spent: Decimal
    limit: Decimal
    month_spent: Decimal
    month_limit: Decimal

    @property
    def block(self) -> AiBlock | None:
        if self.month_spent >= self.month_limit or self.limit == 0:
            return AiBlock.PAUSED
        if self.spent >= self.limit:
            return AiBlock.DAILY_LIMIT
        return None

    @property
    def usage_percent(self) -> int | None:
        match self.block:
            case AiBlock.PAUSED:
                return None
            case AiBlock.DAILY_LIMIT:
                return 100
            case None:
                return int(self.spent * 100 // self.limit)
