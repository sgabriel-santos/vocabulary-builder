"""fuso horário da conta e dia em que cada nota foi contada

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-27 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0016"
down_revision: str | Sequence[str] | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Fuso escrito literalmente: migração não importa código do app.
_BACKFILL = """
UPDATE review_logs SET study_day = (reviewed_at AT TIME ZONE 'America/Sao_Paulo')::date
"""
# Atende a imagem anterior, que não grava a coluna (rollback ou durante o deploy).
_DEFAULT = "(now() AT TIME ZONE 'America/Sao_Paulo')::date"


def upgrade() -> None:
    op.add_column("review_logs", sa.Column("study_day", sa.Date(), nullable=True))
    op.execute(_BACKFILL)
    op.alter_column("review_logs", "study_day", nullable=False, server_default=sa.text(_DEFAULT))
    op.drop_index("ix_review_logs_user_id_reviewed_at", table_name="review_logs")
    op.create_index("ix_review_logs_user_id_study_day", "review_logs", ["user_id", "study_day"])
    op.add_column("users", sa.Column("time_zone", sa.String(length=64), nullable=True))
    op.add_column(
        "users", sa.Column("time_zone_changed_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("users", "time_zone_changed_at")
    op.drop_column("users", "time_zone")
    op.drop_index("ix_review_logs_user_id_study_day", table_name="review_logs")
    op.create_index("ix_review_logs_user_id_reviewed_at", "review_logs", ["user_id", "reviewed_at"])
    op.drop_column("review_logs", "study_day")
