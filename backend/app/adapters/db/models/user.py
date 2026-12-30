import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.adapters.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "password_hash IS NOT NULL OR google_sub IS NOT NULL", name="has_credential"
        ),
    )

    email: Mapped[str] = mapped_column(String(320), unique=True)
    # Nulo em conta que só entra com o Google.
    password_hash: Mapped[str | None] = mapped_column(Text)
    google_sub: Mapped[str | None] = mapped_column(String(255), unique=True)
    invite_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("invites.id", ondelete="SET NULL")
    )
    suspended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Nulo enquanto nenhum aparelho informar: vale o de Brasília (RN-001).
    time_zone: Mapped[str | None] = mapped_column(String(64))
    time_zone_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
