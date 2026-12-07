import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.adapters.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, in_list
from app.domain.audio import MAX_AUDIO_ATTEMPTS, AudioStatus


class AudioClip(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """O áudio de um texto e, enquanto não fica pronto, o item da fila de áudio (ADR 0014)."""

    __tablename__ = "audio_clips"
    __table_args__ = (
        # Hash em vez do texto: frases de contexto passam do limite de tamanho do btree.
        UniqueConstraint("user_id", "voice", "text_hash"),
        CheckConstraint(in_list("status", AudioStatus), name="status"),
        CheckConstraint(f"attempts BETWEEN 0 AND {MAX_AUDIO_ATTEMPTS}", name="attempts_range"),
        Index(
            "ix_audio_clips_queue",
            "queued_at",
            "id",
            postgresql_where=text(f"status = '{AudioStatus.PENDING.value}'"),
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    voice: Mapped[str] = mapped_column(String(64))
    text: Mapped[str] = mapped_column(Text)
    text_hash: Mapped[bytes] = mapped_column(LargeBinary)
    status: Mapped[str] = mapped_column(
        String(16), default=AudioStatus.PENDING.value, server_default=AudioStatus.PENDING.value
    )
    attempts: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    processing_id: Mapped[uuid.UUID | None]
    queued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ready_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    size_bytes: Mapped[int | None] = mapped_column(Integer)
    mime_type: Mapped[str | None] = mapped_column(String(32))
    last_error_code: Mapped[str | None] = mapped_column(String(64))
