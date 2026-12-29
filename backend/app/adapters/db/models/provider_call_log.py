import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.adapters.db.base import Base, UUIDPrimaryKeyMixin, in_list
from app.domain.enrichment import ProcessingOutcome, ProviderOperation

ERROR_MESSAGE_MAX = 500


class ProviderCallLog(UUIDPrimaryKeyMixin, Base):
    """Uma linha por chamada ao provedor de IA (RF-020); base do gasto diário (RN-014)."""

    __tablename__ = "provider_call_logs"
    __table_args__ = (
        CheckConstraint(in_list("operation", ProviderOperation), name="operation"),
        CheckConstraint(
            in_list("processing_outcome", ProcessingOutcome), name="processing_outcome"
        ),
        Index(None, "user_id", "created_at"),
        Index(None, "created_at"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # SET NULL: o gasto de um termo excluído continua contando no dia.
    term_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("terms.id", ondelete="SET NULL"))
    processing_id: Mapped[uuid.UUID]
    provider: Mapped[str] = mapped_column(String(32))
    model: Mapped[str] = mapped_column(String(64))
    operation: Mapped[str] = mapped_column(String(24))
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    # Caracteres cobrados pelo TTS; nulo nas chamadas de LLM e nas falhas.
    input_characters: Mapped[int | None] = mapped_column(Integer)
    latency_ms: Mapped[int] = mapped_column(Integer)
    estimated_cost_usd: Mapped[Decimal] = mapped_column(Numeric(12, 8))
    success: Mapped[bool]
    error_code: Mapped[str | None] = mapped_column(String(64))
    error_message: Mapped[str | None] = mapped_column(String(ERROR_MESSAGE_MAX))
    processing_outcome: Mapped[str | None] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
