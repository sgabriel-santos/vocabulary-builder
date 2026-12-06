import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    UniqueConstraint,
    false,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.adapters.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, in_list
from app.domain.review import CardSkill, Phase


class Card(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "cards"
    __table_args__ = (
        UniqueConstraint("term_id", "skill"),
        CheckConstraint(in_list("skill", CardSkill), name="skill"),
        CheckConstraint(in_list("phase", Phase), name="phase"),
        CheckConstraint("reps >= 0", name="reps_non_negative"),
        CheckConstraint("lapses >= 0", name="lapses_non_negative"),
        CheckConstraint("front_cursor >= 0", name="front_cursor_non_negative"),
        Index(
            "ix_cards_user_id_due_at", "user_id", "due_at", postgresql_where=text("NOT suspended")
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    term_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("terms.id", ondelete="CASCADE"))
    skill: Mapped[str] = mapped_column(
        String(16), default=CardSkill.MEANING.value, server_default=CardSkill.MEANING.value
    )
    phase: Mapped[str] = mapped_column(
        String(16), default=Phase.LEARNING.value, server_default=Phase.LEARNING.value
    )
    step: Mapped[int | None] = mapped_column(SmallInteger, default=0, server_default="0")
    # Nulas enquanto o cartão é novo (`reps = 0`).
    stability: Mapped[float | None] = mapped_column(Float)
    difficulty: Mapped[float | None] = mapped_column(Float)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_review_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reps: Mapped[int] = mapped_column(default=0, server_default="0")
    lapses: Mapped[int] = mapped_column(default=0, server_default="0")
    front_cursor: Mapped[int] = mapped_column(default=0, server_default="0")
    suspended: Mapped[bool] = mapped_column(default=False, server_default=false())
    # Primeiro `ready` do termo: ordena os novos (RN-008).
    term_ready_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Concorrência otimista: muda a cada nota, desfazer e suspensão (RN-011).
    version: Mapped[int] = mapped_column(default=1, server_default="1")
