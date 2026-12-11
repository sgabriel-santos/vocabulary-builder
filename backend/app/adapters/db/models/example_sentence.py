import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, SmallInteger, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.adapters.db.base import Base, UUIDPrimaryKeyMixin, in_list
from app.domain.enrichment import SENTENCE_MAX, SENTENCE_TRANSLATION_MAX, SentenceOrigin


class ExampleSentence(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "example_sentences"
    __table_args__ = (
        CheckConstraint(in_list("origin", SentenceOrigin), name="origin"),
        CheckConstraint("sense_index >= 0", name="sense_index_non_negative"),
    )

    term_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("terms.id", ondelete="CASCADE"), index=True
    )
    text: Mapped[str] = mapped_column(String(SENTENCE_MAX))
    translation_pt: Mapped[str | None] = mapped_column(String(SENTENCE_TRANSLATION_MAX))
    origin: Mapped[str] = mapped_column(String(16))
    # Ordem das frases da IA; frases próprias ficam nulas e seguem `created_at`.
    position: Mapped[int | None] = mapped_column(SmallInteger)
    # Sentido (0-based em `payload.senses`) das frases da IA geradas a partir do prompt v2.
    sense_index: Mapped[int | None] = mapped_column(SmallInteger)
    # Forma usada no texto da frase (flexionada), quando difere do termo (RN-008).
    used_form: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
