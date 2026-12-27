"""lembretes: preferências da conta, aparelhos com push e avisos decididos por dia

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-26 18:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0014"
down_revision: str | Sequence[str] | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "reminder_preferences",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("reminder_time", sa.Time(), server_default=sa.text("'19:00:00'"), nullable=False),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("schedule_updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("offers_count", sa.SmallInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("last_offer_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_reminder_preferences")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_reminder_preferences_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "reminder_time BETWEEN '06:00:00' AND '21:00:00'"
            " AND EXTRACT(MINUTE FROM reminder_time) IN (0, 30)"
            " AND EXTRACT(SECOND FROM reminder_time) = 0",
            name=op.f("ck_reminder_preferences_reminder_time_valid"),
        ),
        sa.CheckConstraint(
            "offers_count BETWEEN 0 AND 2",
            name=op.f("ck_reminder_preferences_offers_count_range"),
        ),
        sa.CheckConstraint(
            "NOT enabled OR (activated_at IS NOT NULL AND schedule_updated_at IS NOT NULL)",
            name=op.f("ck_reminder_preferences_enabled_requires_activation"),
        ),
    )
    op.create_table(
        "push_devices",
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("endpoint", sa.String(length=2048), nullable=False),
        sa.Column("p256dh", sa.String(length=128), nullable=False),
        sa.Column("auth", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("session_id", name=op.f("pk_push_devices")),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["sessions.id"],
            name=op.f("fk_push_devices_session_id_sessions"),
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("endpoint", name=op.f("uq_push_devices_endpoint")),
    )
    op.create_table(
        "reminder_slots",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("slot", sa.String(length=16), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=True),
        sa.Column("text_key", sa.String(length=24), nullable=True),
        sa.Column("variant", sa.SmallInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reminder_slots")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_reminder_slots_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "user_id", "day", "slot", name=op.f("uq_reminder_slots_user_id_day_slot")
        ),
        sa.UniqueConstraint(
            "user_id", "day", "kind", name=op.f("uq_reminder_slots_user_id_day_kind")
        ),
        sa.CheckConstraint(
            "num_nulls(kind, text_key, variant) IN (0, 3)",
            name=op.f("ck_reminder_slots_notice_all_or_none"),
        ),
    )


def downgrade() -> None:
    op.drop_table("reminder_slots")
    op.drop_table("push_devices")
    op.drop_table("reminder_preferences")
