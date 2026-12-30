import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.adapters.db.base import Base, UUIDPrimaryKeyMixin


class GoogleFlow(UUIDPrimaryKeyMixin, Base):
    """Ida ao Google e identidade confirmada, até a conta existir."""

    __tablename__ = "google_flows"
    __table_args__ = (
        CheckConstraint("num_nulls(google_sub, email) IN (0, 2)", name="identity_all_or_none"),
    )

    # SHA-256 (hex) do token; o token em si só existe no cookie.
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    # Nulo depois de usado: o retorno do Google vale uma vez.
    state: Mapped[str | None] = mapped_column(String(64))
    nonce: Mapped[str] = mapped_column(String(64))
    code_verifier: Mapped[str] = mapped_column(String(128))
    invite_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("invites.id", ondelete="CASCADE")
    )
    return_to: Mapped[str | None] = mapped_column(String(512))
    google_sub: Mapped[str | None] = mapped_column(String(255))
    email: Mapped[str | None] = mapped_column(String(320))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
