from datetime import datetime

from sqlalchemy import DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.adapters.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str] = mapped_column(Text)
    suspended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Nulo enquanto nenhum aparelho informar: vale o de Brasília (RN-001).
    time_zone: Mapped[str | None] = mapped_column(String(64))
    time_zone_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
