"""dias estudados (com recuperação do histórico) e marca de nota além da meta

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-22 10:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0011"
down_revision: str | Sequence[str] | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Fuso escrito literalmente: migração não importa código do app.
_BACKFILL = """
INSERT INTO study_days (user_id, day, activity_count)
SELECT user_id, day, count(*)
FROM (
    SELECT user_id, (reviewed_at AT TIME ZONE 'America/Sao_Paulo')::date AS day
    FROM review_logs
    UNION ALL
    SELECT r.user_id, (a.created_at AT TIME ZONE 'America/Sao_Paulo')::date
    FROM practice_attempts a JOIN practice_rounds r ON r.id = a.round_id
) AS activity
GROUP BY user_id, day
"""


def upgrade() -> None:
    op.create_table(
        "study_days",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("activity_count", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("user_id", "day", name=op.f("pk_study_days")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_study_days_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "activity_count >= 1", name=op.f("ck_study_days_activity_count_positive")
        ),
    )
    op.add_column(
        "review_logs",
        sa.Column("beyond_goal", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.execute(_BACKFILL)


def downgrade() -> None:
    op.drop_column("review_logs", "beyond_goal")
    op.drop_table("study_days")
