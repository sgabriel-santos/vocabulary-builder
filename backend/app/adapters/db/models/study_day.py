import uuid
from datetime import date

from sqlalchemy import CheckConstraint, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.adapters.db.base import Base


class StudyDay(Base):
    """Dia estudado da conta, sem ligação com cartões nem rodadas: sobrevive à exclusão (RN-004)."""

    __tablename__ = "study_days"
    __table_args__ = (CheckConstraint("activity_count >= 1", name="activity_count_positive"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    day: Mapped[date] = mapped_column(primary_key=True)  # dia no fuso da conta
    activity_count: Mapped[int]
