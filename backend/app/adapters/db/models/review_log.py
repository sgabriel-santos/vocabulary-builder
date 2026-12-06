import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.adapters.db.base import Base, UUIDPrimaryKeyMixin, in_list
from app.domain.review import ExerciseType, FrontKind, Rating, RatingSource


class ReviewLog(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "review_logs"
    __table_args__ = (
        CheckConstraint(in_list("rating", Rating), name="rating"),
        CheckConstraint(in_list("rating_source", RatingSource), name="rating_source"),
        CheckConstraint(in_list("exercise_type", ExerciseType), name="exercise_type"),
        CheckConstraint(in_list("front_kind", FrontKind), name="front_kind"),
        CheckConstraint("duration_ms >= 0", name="duration_ms_non_negative"),
        Index("ix_review_logs_user_id_reviewed_at", "user_id", "reviewed_at"),
        Index("ix_review_logs_card_id_reviewed_at", "card_id", "reviewed_at"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    card_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cards.id", ondelete="CASCADE"))
    rating: Mapped[str] = mapped_column(String(8))
    rating_source: Mapped[str] = mapped_column(String(8))
    exercise_type: Mapped[str] = mapped_column(String(24))
    front_kind: Mapped[str | None] = mapped_column(String(16))
    # Sem FK: as frases da IA são trocadas a cada reprocessamento.
    front_ref_id: Mapped[uuid.UUID | None]
    duration_ms: Mapped[int]
    was_new: Mapped[bool]
    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    state_before: Mapped[dict[str, Any]] = mapped_column(JSONB)
    state_after: Mapped[dict[str, Any]] = mapped_column(JSONB)
    card_version_after: Mapped[int]
