import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, SmallInteger, String
from sqlalchemy import text as sql_text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.adapters.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, in_list
from app.domain.enrichment import SENTENCE_MAX, SENTENCE_TRANSLATION_MAX
from app.domain.exercises import MaterialStatus

_PENDING = f"status = '{MaterialStatus.PENDING.value}'"


class TermDistractors(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Distratores da múltipla escolha; a fila é o próprio item (ADR 0014)."""

    __tablename__ = "term_distractors"
    __table_args__ = (
        CheckConstraint(in_list("status", MaterialStatus), name="status"),
        CheckConstraint("attempts >= 0", name="attempts_non_negative"),
        Index("ix_term_distractors_queue", "queued_at", "id", postgresql_where=sql_text(_PENDING)),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    term_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("terms.id", ondelete="CASCADE"), unique=True
    )
    enrichment_revision: Mapped[int]
    status: Mapped[str] = mapped_column(String(16))
    attempts: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    processing_id: Mapped[uuid.UUID | None]
    queued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    options: Mapped[list[str] | None] = mapped_column(JSONB)
    model: Mapped[str | None] = mapped_column(String(64))
    prompt_version: Mapped[str | None] = mapped_column(String(32))
    ready_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error_code: Mapped[str | None] = mapped_column(String(64))


class GapSentence(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Frase de lacuna de um cartão; uma frase por uso (RN-010)."""

    __tablename__ = "gap_sentences"
    __table_args__ = (
        CheckConstraint(in_list("status", MaterialStatus), name="status"),
        CheckConstraint("attempts >= 0", name="attempts_non_negative"),
        CheckConstraint("sense_index >= 0", name="sense_index_non_negative"),
        Index("ix_gap_sentences_queue", "queued_at", "id", postgresql_where=sql_text(_PENDING)),
        Index(
            "ix_gap_sentences_card_unused", "card_id", postgresql_where=sql_text("used_at IS NULL")
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    card_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cards.id", ondelete="CASCADE"))
    enrichment_revision: Mapped[int]
    status: Mapped[str] = mapped_column(String(16))
    attempts: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    processing_id: Mapped[uuid.UUID | None]
    queued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_error_code: Mapped[str | None] = mapped_column(String(64))
    model: Mapped[str | None] = mapped_column(String(64))
    prompt_version: Mapped[str | None] = mapped_column(String(32))
    sense_index: Mapped[int | None] = mapped_column(SmallInteger)
    text: Mapped[str | None] = mapped_column(String(SENTENCE_MAX))
    parts: Mapped[list[list[int]] | None] = mapped_column(JSONB)
    other_forms: Mapped[list[str] | None] = mapped_column(JSONB)
    translation_pt: Mapped[str | None] = mapped_column(String(SENTENCE_TRANSLATION_MAX))
    translation_highlight: Mapped[list[int] | None] = mapped_column(JSONB)
    ready_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
