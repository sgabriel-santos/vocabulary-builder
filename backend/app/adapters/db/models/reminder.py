import uuid
from datetime import date, datetime, time

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    SmallInteger,
    String,
    Time,
    UniqueConstraint,
    false,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.adapters.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, in_list
from app.domain.reminders import (
    DEFAULT_REMINDER_TIME,
    OFFERS_MAX,
    REMINDER_TIME_MAX,
    REMINDER_TIME_MIN,
    NoticeKind,
    Slot,
)


class ReminderPreferences(Base):
    """Lembretes da conta; sem linha equivale a nunca ativado."""

    __tablename__ = "reminder_preferences"
    __table_args__ = (
        CheckConstraint(
            f"reminder_time BETWEEN '{REMINDER_TIME_MIN}' AND '{REMINDER_TIME_MAX}'"
            " AND EXTRACT(MINUTE FROM reminder_time) IN (0, 30)"
            " AND EXTRACT(SECOND FROM reminder_time) = 0",
            name="reminder_time_valid",
        ),
        CheckConstraint(f"offers_count BETWEEN 0 AND {OFFERS_MAX}", name="offers_count_range"),
        CheckConstraint(
            "NOT enabled OR (activated_at IS NOT NULL AND schedule_updated_at IS NOT NULL)",
            name="enabled_requires_activation",
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    enabled: Mapped[bool] = mapped_column(server_default=false())
    reminder_time: Mapped[time] = mapped_column(
        Time, server_default=text(f"'{DEFAULT_REMINDER_TIME}'")
    )
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    schedule_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    offers_count: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    last_offer_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class PushDevice(TimestampMixin, Base):
    """Registro de push de um login. Nenhuma coluna pode ir para log, resposta ou exceção."""

    __tablename__ = "push_devices"

    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sessions.id", ondelete="CASCADE"), primary_key=True
    )
    endpoint: Mapped[str] = mapped_column(String(2048), unique=True)
    p256dh: Mapped[str] = mapped_column(String(128))
    auth: Mapped[str] = mapped_column(String(64))


class ReminderSlot(UUIDPrimaryKeyMixin, Base):
    """Decisão de um horário da conta no dia; `kind` nulo = decidido não avisar."""

    __tablename__ = "reminder_slots"
    __table_args__ = (
        UniqueConstraint("user_id", "day", "slot"),
        UniqueConstraint("user_id", "day", "kind"),
        CheckConstraint(in_list("slot", Slot), name="slot"),
        CheckConstraint(in_list("kind", NoticeKind), name="kind"),
        CheckConstraint("num_nulls(kind, text_key, variant) IN (0, 3)", name="notice_all_or_none"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    day: Mapped[date]  # dia no fuso da conta
    slot: Mapped[str] = mapped_column(String(16))
    kind: Mapped[str | None] = mapped_column(String(16))
    text_key: Mapped[str | None] = mapped_column(String(24))
    variant: Mapped[int | None] = mapped_column(SmallInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
