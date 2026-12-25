import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, SmallInteger, String
from sqlalchemy import text as sql_text
from sqlalchemy.orm import Mapped, mapped_column

from app.adapters.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, in_list
from app.domain.exercises import MaterialStatus
from app.domain.translations import CONTEXT_TRANSLATION_MAX


class OccurrenceTranslation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Tradução da frase de contexto; a fila é o próprio item (ADR 0014)."""

    __tablename__ = "occurrence_translations"
    __table_args__ = (
        CheckConstraint(in_list("status", MaterialStatus), name="status"),
        CheckConstraint("failed_days >= 0", name="failed_days_non_negative"),
        CheckConstraint(
            "status <> 'ready' OR translation_pt IS NOT NULL", name="ready_has_translation"
        ),
        Index(
            "ix_occurrence_translations_queue",
            "occurrence_id",
            postgresql_where=sql_text(f"status = '{MaterialStatus.PENDING.value}'"),
        ),
    )

    occurrence_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("occurrences.id", ondelete="CASCADE"), unique=True
    )
    status: Mapped[str] = mapped_column(String(16))
    processing_id: Mapped[uuid.UUID | None]
    failed_days: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    last_error_code: Mapped[str | None] = mapped_column(String(64))
    translation_pt: Mapped[str | None] = mapped_column(String(CONTEXT_TRANSLATION_MAX))
    model: Mapped[str | None] = mapped_column(String(64))
    prompt_version: Mapped[str | None] = mapped_column(String(32))
    ready_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
