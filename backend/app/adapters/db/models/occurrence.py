import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, SmallInteger, String
from sqlalchemy.orm import Mapped, mapped_column

from app.adapters.db.base import Base, UUIDPrimaryKeyMixin
from app.domain.suggestions import DISTINCTION_MAX, SOURCE_TEXT_MAX
from app.domain.terms import CONTEXT_MAX, TERM_MAX, URL_MAX


class Occurrence(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "occurrences"
    __table_args__ = (
        CheckConstraint("source_timestamp_seconds >= 0", name="source_timestamp_non_negative"),
        CheckConstraint("sense_index >= 0", name="sense_index_non_negative"),
        CheckConstraint(
            "source_distinction_pt IS NULL OR source_text_pt IS NOT NULL",
            name="distinction_requires_source_text",
        ),
    )

    term_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("terms.id", ondelete="CASCADE"), index=True
    )
    original_text: Mapped[str] = mapped_column(String(TERM_MAX))
    context_sentence: Mapped[str | None] = mapped_column(String(CONTEXT_MAX))
    source_url: Mapped[str | None] = mapped_column(String(URL_MAX))
    source_timestamp_seconds: Mapped[int | None] = mapped_column(Integer)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Índice (0-based) do sentido em `term_enrichments.payload.senses` (RN-003).
    sense_index: Mapped[int | None] = mapped_column(SmallInteger)
    # Sentido pretendido da captura em português; não editável (F-24, RN-004).
    source_text_pt: Mapped[str | None] = mapped_column(String(SOURCE_TEXT_MAX))
    source_distinction_pt: Mapped[str | None] = mapped_column(String(DISTINCTION_MAX))
