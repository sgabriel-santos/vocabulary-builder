from decimal import Decimal

import pytest

from app.domain.ai_limits import AiBlock, BudgetStatus


def _status(
    spent: str = "0", limit: str = "0.20", month_spent: str = "0", month_limit: str = "20"
) -> BudgetStatus:
    return BudgetStatus(Decimal(spent), Decimal(limit), Decimal(month_spent), Decimal(month_limit))


@pytest.mark.parametrize(
    ("status", "block"),
    [
        (_status(), None),
        (_status(spent="0.20"), AiBlock.DAILY_LIMIT),
        (_status(month_spent="20"), AiBlock.PAUSED),
        (_status(spent="0.30", month_spent="21"), AiBlock.PAUSED),
        (_status(limit="0"), AiBlock.PAUSED),
        (_status(month_limit="0"), AiBlock.PAUSED),
    ],
)
def test_block(status: BudgetStatus, block: AiBlock | None) -> None:
    assert status.block == block


@pytest.mark.parametrize(
    ("spent", "percent"), [("0", 0), ("0.399", 39), ("0.999", 99), ("1", 100), ("1.5", 100)]
)
def test_usage_percent(spent: str, percent: int) -> None:
    assert _status(spent=spent, limit="1").usage_percent == percent


def test_usage_percent_is_absent_when_paused() -> None:
    assert _status(month_spent="20").usage_percent is None
