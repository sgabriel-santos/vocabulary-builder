import uuid

from sqlalchemy import CheckConstraint, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.adapters.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.domain.terms import NOTES_MAX, TERM_MAX, TermOrigin, TermStatus, TermType


def _in_list(column: str, values: type[TermStatus | TermOrigin | TermType]) -> str:
    return f"{column} IN ({', '.join(f"'{v.value}'" for v in values)})"


class Term(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "terms"
    __table_args__ = (
        UniqueConstraint("user_id", "normalized_text"),
        CheckConstraint(f"char_length(notes) <= {NOTES_MAX}", name="notes_length"),
        CheckConstraint(_in_list("status", TermStatus), name="status"),
        CheckConstraint(_in_list("term_type", TermType), name="term_type"),
        CheckConstraint(_in_list("origin", TermOrigin), name="origin"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    text: Mapped[str] = mapped_column(String(TERM_MAX))
    normalized_text: Mapped[str] = mapped_column(String(TERM_MAX))
    notes: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), server_default=TermStatus.PENDING.value)
    term_type: Mapped[str | None] = mapped_column(String(16))
    origin: Mapped[str] = mapped_column(String(24))
