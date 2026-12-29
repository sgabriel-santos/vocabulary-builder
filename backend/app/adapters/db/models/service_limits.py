from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, Numeric, SmallInteger, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.adapters.db.base import Base
from app.domain.ai_limits import DEFAULT_MONTHLY_COST_LIMIT


class ServiceLimits(Base):
    """Limite global de gasto com IA (RF-010). Uma linha só."""

    __tablename__ = "service_limits"
    __table_args__ = (
        CheckConstraint("id = 1", name="single_row"),
        CheckConstraint("monthly_cost_limit_usd >= 0", name="monthly_cost_limit_range"),
    )

    id: Mapped[int] = mapped_column(
        SmallInteger, primary_key=True, autoincrement=False, server_default=text("1")
    )
    monthly_cost_limit_usd: Mapped[Decimal] = mapped_column(
        Numeric(8, 2), server_default=str(DEFAULT_MONTHLY_COST_LIMIT)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
