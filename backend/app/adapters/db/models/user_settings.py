import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Numeric,
    SmallInteger,
    String,
    Text,
    false,
    func,
    true,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.adapters.db.base import Base
from app.domain.enrichment import (
    DAILY_COST_LIMIT_MAX,
    DEFAULT_DAILY_COST_LIMIT,
    INTERESTS_MAX,
)
from app.domain.review import (
    DEFAULT_DESIRED_RETENTION,
    DEFAULT_LEECH_LAPSES,
    DEFAULT_MASTERED_STABILITY_DAYS,
    LEECH_LAPSES_MAX,
    LEECH_LAPSES_MIN,
    MASTERED_DAYS_MAX,
    MASTERED_DAYS_MIN,
    RETENTION_MAX,
    RETENTION_MIN,
)


def _between(column: str, low: object, high: object) -> CheckConstraint:
    return CheckConstraint(f"{column} BETWEEN {low} AND {high}", name=f"{column}_range")


class UserSettings(Base):
    __tablename__ = "user_settings"
    __table_args__ = (
        CheckConstraint(
            f"daily_cost_limit_usd >= 0 AND daily_cost_limit_usd <= {DAILY_COST_LIMIT_MAX}",
            name="daily_cost_limit_range",
        ),
        _between("desired_retention", RETENTION_MIN, RETENTION_MAX),
        _between("mastered_stability_days", MASTERED_DAYS_MIN, MASTERED_DAYS_MAX),
        _between("leech_lapses", LEECH_LAPSES_MIN, LEECH_LAPSES_MAX),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    interests: Mapped[str | None] = mapped_column(String(INTERESTS_MAX))
    interest_topics: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    daily_cost_limit_usd: Mapped[Decimal] = mapped_column(
        Numeric(4, 2), server_default=str(DEFAULT_DAILY_COST_LIMIT)
    )
    desired_retention: Mapped[Decimal] = mapped_column(
        Numeric(3, 2), server_default=str(DEFAULT_DESIRED_RETENTION)
    )
    mastered_stability_days: Mapped[int] = mapped_column(
        SmallInteger, server_default=str(DEFAULT_MASTERED_STABILITY_DAYS)
    )
    leech_lapses: Mapped[int] = mapped_column(
        SmallInteger, server_default=str(DEFAULT_LEECH_LAPSES)
    )
    autoplay_term: Mapped[bool] = mapped_column(server_default=false())
    autoplay_sentence: Mapped[bool] = mapped_column(server_default=false())
    sound_effects: Mapped[bool] = mapped_column(server_default=true())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
