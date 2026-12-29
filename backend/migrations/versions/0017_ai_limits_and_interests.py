"""limite global de IA, suspensão de conta e temas de interesse

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-28 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0017"
down_revision: str | Sequence[str] | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Contas sem linha usavam o padrão do código (0,50): gravar antes de baixar o padrão.
_KEEP_CURRENT_LIMIT = """
INSERT INTO user_settings (user_id, daily_cost_limit_usd)
SELECT id, 0.50 FROM users u
WHERE NOT EXISTS (SELECT 1 FROM user_settings s WHERE s.user_id = u.id)
"""


def upgrade() -> None:
    op.execute(_KEEP_CURRENT_LIMIT)
    op.alter_column("user_settings", "daily_cost_limit_usd", server_default=sa.text("'0.20'"))
    op.add_column(
        "user_settings",
        sa.Column(
            "interest_topics",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
    )
    op.add_column("users", sa.Column("suspended_at", sa.DateTime(timezone=True), nullable=True))
    op.create_table(
        "service_limits",
        sa.Column("id", sa.SmallInteger(), server_default=sa.text("1"), autoincrement=False),
        sa.Column(
            "monthly_cost_limit_usd",
            sa.Numeric(8, 2),
            server_default=sa.text("'20.00'"),
            nullable=False,
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("id = 1", name=op.f("ck_service_limits_single_row")),
        sa.CheckConstraint(
            "monthly_cost_limit_usd >= 0",
            name=op.f("ck_service_limits_monthly_cost_limit_range"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_service_limits")),
    )
    op.execute("INSERT INTO service_limits DEFAULT VALUES")
    op.create_index("ix_provider_call_logs_created_at", "provider_call_logs", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_provider_call_logs_created_at", table_name="provider_call_logs")
    op.drop_table("service_limits")
    op.drop_column("users", "suspended_at")
    op.drop_column("user_settings", "interest_topics")
    # As linhas inseridas ficam: equivalem ao padrão anterior.
    op.alter_column("user_settings", "daily_cost_limit_usd", server_default=sa.text("'0.50'"))
