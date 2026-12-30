from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Integer, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.adapters.db.base import Base, UUIDPrimaryKeyMixin
from app.domain.invites import NOTE_MAX


class Invite(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "invites"
    __table_args__ = (
        CheckConstraint("max_accounts >= 1", name="max_accounts_range"),
        CheckConstraint("used_accounts BETWEEN 0 AND max_accounts", name="used_accounts_range"),
    )

    # SHA-256 (hex) do token; o link só é mostrado na criação (RF-001).
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    note: Mapped[str | None] = mapped_column(String(NOTE_MAX))
    max_accounts: Mapped[int] = mapped_column(Integer)
    # Contador, e não a contagem das contas: excluir uma conta não devolve o uso (RN-015).
    used_accounts: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
