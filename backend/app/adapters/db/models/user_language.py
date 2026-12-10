import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    false,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.adapters.db.base import Base, in_list
from app.domain.enrichment import CefrLevel
from app.domain.languages import LANGUAGE_CODE_MAX, Language
from app.domain.review import (
    NEW_PER_DAY_MAX,
    NEW_PER_DAY_MIN,
    REVIEWS_PER_DAY_MAX,
    REVIEWS_PER_DAY_MIN,
)


class UserLanguage(Base):
    """Idioma em estudo do usuário, com as configurações por idioma (RN-003, RN-005)."""

    __tablename__ = "user_languages"
    __table_args__ = (
        CheckConstraint(in_list("language", Language), name="language"),
        CheckConstraint(in_list("cefr_level", CefrLevel), name="cefr_level"),
        CheckConstraint(
            f"new_cards_per_day BETWEEN {NEW_PER_DAY_MIN} AND {NEW_PER_DAY_MAX}",
            name="new_cards_per_day_range",
        ),
        CheckConstraint(
            f"reviews_per_day BETWEEN {REVIEWS_PER_DAY_MIN} AND {REVIEWS_PER_DAY_MAX}",
            name="reviews_per_day_range",
        ),
        Index(
            "ux_user_languages_active",
            "user_id",
            unique=True,
            postgresql_where=text("active"),
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    language: Mapped[str] = mapped_column(String(LANGUAGE_CODE_MAX), primary_key=True)
    cefr_level: Mapped[str] = mapped_column(String(2))
    new_cards_per_day: Mapped[int] = mapped_column(SmallInteger)
    reviews_per_day: Mapped[int] = mapped_column(SmallInteger)
    active: Mapped[bool] = mapped_column(server_default=false())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
