"""configurações por idioma: remove nível e limites diários de user_settings

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-10 13:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0008"
down_revision: str | Sequence[str] | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_column("user_settings", "cefr_level")
    op.drop_column("user_settings", "new_cards_per_day")
    op.drop_column("user_settings", "reviews_per_day")


def downgrade() -> None:
    op.add_column(
        "user_settings",
        sa.Column("cefr_level", sa.String(length=2), server_default="B1", nullable=False),
    )
    op.add_column(
        "user_settings",
        sa.Column("new_cards_per_day", sa.SmallInteger(), server_default="10", nullable=False),
    )
    op.add_column(
        "user_settings",
        sa.Column("reviews_per_day", sa.SmallInteger(), server_default="100", nullable=False),
    )
    op.execute(
        """
        UPDATE user_settings s
        SET cefr_level = l.cefr_level,
            new_cards_per_day = l.new_cards_per_day,
            reviews_per_day = l.reviews_per_day
        FROM user_languages l
        WHERE l.user_id = s.user_id AND l.language = 'en'
        """
    )
    op.create_check_constraint(
        op.f("ck_user_settings_cefr_level"),
        "user_settings",
        "cefr_level IN ('A1', 'A2', 'B1', 'B2', 'C1', 'C2')",
    )
    op.create_check_constraint(
        op.f("ck_user_settings_new_cards_per_day_range"),
        "user_settings",
        "new_cards_per_day BETWEEN 0 AND 50",
    )
    op.create_check_constraint(
        op.f("ck_user_settings_reviews_per_day_range"),
        "user_settings",
        "reviews_per_day BETWEEN 10 AND 500",
    )
