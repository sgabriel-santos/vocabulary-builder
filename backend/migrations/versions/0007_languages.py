"""idiomas de estudo: perfil por usuário, idioma em termos e rodadas, forma usada na frase

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-10 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0007"
down_revision: str | Sequence[str] | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_LANGUAGE_CHECK = "language IN ('en', 'ko')"


def upgrade() -> None:
    op.create_table(
        "user_languages",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("language", sa.String(length=8), nullable=False),
        sa.Column("cefr_level", sa.String(length=2), nullable=False),
        sa.Column("new_cards_per_day", sa.SmallInteger(), nullable=False),
        sa.Column("reviews_per_day", sa.SmallInteger(), nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("user_id", "language", name=op.f("pk_user_languages")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_user_languages_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(_LANGUAGE_CHECK, name=op.f("ck_user_languages_language")),
        sa.CheckConstraint(
            "cefr_level IN ('A1', 'A2', 'B1', 'B2', 'C1', 'C2')",
            name=op.f("ck_user_languages_cefr_level"),
        ),
        sa.CheckConstraint(
            "new_cards_per_day BETWEEN 0 AND 50",
            name=op.f("ck_user_languages_new_cards_per_day_range"),
        ),
        sa.CheckConstraint(
            "reviews_per_day BETWEEN 10 AND 500",
            name=op.f("ck_user_languages_reviews_per_day_range"),
        ),
    )
    op.create_index(
        "ux_user_languages_active",
        "user_languages",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("active"),
    )
    op.execute(
        "INSERT INTO user_languages (user_id, language, cefr_level, new_cards_per_day,"
        " reviews_per_day, active, created_at, updated_at)"
        " SELECT u.id, 'en', COALESCE(s.cefr_level, 'B1'), COALESCE(s.new_cards_per_day, 10),"
        " COALESCE(s.reviews_per_day, 100), true, now(), now()"
        " FROM users u LEFT JOIN user_settings s ON s.user_id = u.id"
    )

    for table in ("terms", "practice_rounds"):
        op.add_column(
            table,
            sa.Column("language", sa.String(length=8), server_default="en", nullable=False),
        )
        op.create_check_constraint(op.f(f"ck_{table}_language"), table, _LANGUAGE_CHECK)

    op.drop_constraint(op.f("uq_terms_user_id_normalized_text"), "terms", type_="unique")
    op.create_unique_constraint(
        op.f("uq_terms_user_id_language_normalized_text"),
        "terms",
        ["user_id", "language", "normalized_text"],
    )
    op.drop_index(op.f("ix_practice_rounds_user_id_created_at"), table_name="practice_rounds")
    op.create_index(
        op.f("ix_practice_rounds_user_id_language_created_at"),
        "practice_rounds",
        ["user_id", "language", "created_at"],
        unique=False,
    )

    op.add_column("example_sentences", sa.Column("used_form", sa.String(length=100), nullable=True))


def downgrade() -> None:
    op.drop_column("example_sentences", "used_form")

    op.execute("DELETE FROM practice_rounds WHERE language <> 'en'")
    op.execute("DELETE FROM terms WHERE language <> 'en'")
    op.drop_index(
        op.f("ix_practice_rounds_user_id_language_created_at"), table_name="practice_rounds"
    )
    op.create_index(
        op.f("ix_practice_rounds_user_id_created_at"),
        "practice_rounds",
        ["user_id", "created_at"],
        unique=False,
    )
    op.drop_constraint(op.f("uq_terms_user_id_language_normalized_text"), "terms", type_="unique")
    op.create_unique_constraint(
        op.f("uq_terms_user_id_normalized_text"), "terms", ["user_id", "normalized_text"]
    )

    for table in ("practice_rounds", "terms"):
        op.drop_constraint(op.f(f"ck_{table}_language"), table, type_="check")
        op.drop_column(table, "language")

    op.drop_index("ux_user_languages_active", table_name="user_languages")
    op.drop_table("user_languages")
