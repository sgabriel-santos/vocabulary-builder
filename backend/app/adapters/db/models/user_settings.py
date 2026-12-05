import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.adapters.db.base import Base, in_list
from app.domain.enrichment import (
    DAILY_COST_LIMIT_MAX,
    DEFAULT_CEFR_LEVEL,
    DEFAULT_DAILY_COST_LIMIT,
    INTERESTS_MAX,
    CefrLevel,
)


class UserSettings(Base):
    __tablename__ = "user_settings"
    __table_args__ = (
        CheckConstraint(in_list("cefr_level", CefrLevel), name="cefr_level"),
        CheckConstraint(
            f"daily_cost_limit_usd >= 0 AND daily_cost_limit_usd <= {DAILY_COST_LIMIT_MAX}",
            name="daily_cost_limit_range",
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    cefr_level: Mapped[str] = mapped_column(String(2), server_default=DEFAULT_CEFR_LEVEL.value)
    interests: Mapped[str | None] = mapped_column(String(INTERESTS_MAX))
    daily_cost_limit_usd: Mapped[Decimal] = mapped_column(
        Numeric(4, 2), server_default=str(DEFAULT_DAILY_COST_LIMIT)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
