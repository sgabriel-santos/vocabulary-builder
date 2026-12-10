import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.adapters.db.base import Base, UUIDPrimaryKeyMixin, in_list
from app.domain.languages import DEFAULT_LANGUAGE, LANGUAGE_CODE_MAX, Language
from app.domain.practice import ATTEMPT_TEXT_MAX, TERM_COUNT_MAX, TERM_COUNT_MIN, Naturalness
from app.domain.terms import TERM_MAX

_RECORDING_ALL_OR_NONE = (
    "(recording_id IS NULL AND recording_mime_type IS NULL"
    " AND recording_size_bytes IS NULL AND recorded_at IS NULL)"
    " OR (recording_id IS NOT NULL AND recording_mime_type IS NOT NULL"
    " AND recording_size_bytes IS NOT NULL AND recorded_at IS NOT NULL)"
)


class PracticeRound(UUIDPrimaryKeyMixin, Base):
    """Termos sorteados de uma prática; só existe a partir do 1º envio avaliado (RN-007)."""

    __tablename__ = "practice_rounds"
    __table_args__ = (
        CheckConstraint(in_list("language", Language), name="language"),
        Index(None, "user_id", "language", "created_at"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    language: Mapped[str] = mapped_column(
        String(LANGUAGE_CODE_MAX), server_default=DEFAULT_LANGUAGE.value
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PracticeRoundTerm(Base):
    __tablename__ = "practice_round_terms"
    __table_args__ = (
        # Nulos não colidem: vários termos excluídos podem ficar na mesma rodada.
        UniqueConstraint("round_id", "term_id"),
        CheckConstraint(
            f"position BETWEEN {TERM_COUNT_MIN} AND {TERM_COUNT_MAX}", name="position_range"
        ),
        Index(None, "term_id"),
    )

    round_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("practice_rounds.id", ondelete="CASCADE"), primary_key=True
    )
    position: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    # SET NULL: a rodada guarda o texto do sorteio mesmo com o termo excluído (RN-014).
    term_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("terms.id", ondelete="SET NULL"))
    term_text: Mapped[str] = mapped_column(String(TERM_MAX))


class PracticeAttempt(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "practice_attempts"
    __table_args__ = (
        CheckConstraint(in_list("naturalness", Naturalness), name="naturalness"),
        CheckConstraint(_RECORDING_ALL_OR_NONE, name="recording_all_or_none"),
        Index(None, "round_id", "created_at"),
    )

    round_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("practice_rounds.id", ondelete="CASCADE")
    )
    text: Mapped[str] = mapped_column(String(ATTEMPT_TEXT_MAX))
    evaluation: Mapped[dict[str, Any]] = mapped_column(JSONB)
    # Cópias da avaliação: a lista do histórico e a reconciliação do áudio leem a coluna.
    naturalness: Mapped[str] = mapped_column(String(16))
    suggested_text: Mapped[str] = mapped_column(Text)
    prompt_version: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    recording_id: Mapped[uuid.UUID | None] = mapped_column(unique=True)
    recording_mime_type: Mapped[str | None] = mapped_column(String(32))
    recording_size_bytes: Mapped[int | None] = mapped_column(Integer)
    recorded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
