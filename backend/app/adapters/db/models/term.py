import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    false,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.adapters.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, in_list
from app.domain.languages import LANGUAGE_CODE_MAX, Language
from app.domain.terms import NOTES_MAX, TERM_MAX, TermOrigin, TermStatus, TermType


class Term(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "terms"
    __table_args__ = (
        UniqueConstraint("user_id", "language", "normalized_text"),
        CheckConstraint(f"char_length(notes) <= {NOTES_MAX}", name="notes_length"),
        CheckConstraint(in_list("language", Language), name="language"),
        CheckConstraint(in_list("status", TermStatus), name="status"),
        CheckConstraint(in_list("term_type", TermType), name="term_type"),
        CheckConstraint(in_list("origin", TermOrigin), name="origin"),
        Index(
            "ix_terms_queue",
            "queued_at",
            "id",
            postgresql_where=text(f"status = '{TermStatus.PENDING.value}'"),
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    language: Mapped[str] = mapped_column(String(LANGUAGE_CODE_MAX))
    text: Mapped[str] = mapped_column(String(TERM_MAX))
    normalized_text: Mapped[str] = mapped_column(String(TERM_MAX))
    notes: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), server_default=TermStatus.PENDING.value)
    term_type: Mapped[str | None] = mapped_column(String(16))
    origin: Mapped[str] = mapped_column(String(24))
    # Fila de enriquecimento: o próprio termo é o item (ADR 0014).
    queued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    processing_id: Mapped[uuid.UUID | None]
    reprocess_requested: Mapped[bool] = mapped_column(default=False, server_default=false())
    text_confirmed: Mapped[bool] = mapped_column(default=False, server_default=false())
    merge_target_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("terms.id", ondelete="SET NULL")
    )
    new_context_pending: Mapped[bool] = mapped_column(default=False, server_default=false())
    # Sobe a cada mudança do conteúdo do termo; invalida o material de exercícios (RN-011).
    enrichment_revision: Mapped[int] = mapped_column(default=0, server_default="0")
    spelling_corrected_from: Mapped[str | None] = mapped_column(String(TERM_MAX))
