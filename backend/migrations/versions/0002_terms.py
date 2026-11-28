"""terms e occurrences

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-28 19:28:35.061795

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "terms",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("text", sa.String(length=200), nullable=False),
        sa.Column("normalized_text", sa.String(length=200), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=16), server_default="pending", nullable=False),
        sa.Column("term_type", sa.String(length=16), nullable=True),
        sa.Column("origin", sa.String(length=24), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_terms")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_terms_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "user_id", "normalized_text", name=op.f("uq_terms_user_id_normalized_text")
        ),
        sa.CheckConstraint("char_length(notes) <= 2000", name=op.f("ck_terms_notes_length")),
        sa.CheckConstraint(
            "status IN ('pending', 'enriching', 'ready', 'failed')",
            name=op.f("ck_terms_status"),
        ),
        sa.CheckConstraint(
            "term_type IN ('word', 'phrasal_verb', 'idiom', 'collocation', 'slang', 'acronym', "
            "'other')",
            name=op.f("ck_terms_term_type"),
        ),
        sa.CheckConstraint(
            "origin IN ('manual', 'bulk_import', 'frequency_list', 'video_extraction', 'journal')",
            name=op.f("ck_terms_origin"),
        ),
    )
    op.create_table(
        "occurrences",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("term_id", sa.Uuid(), nullable=False),
        sa.Column("original_text", sa.String(length=200), nullable=False),
        sa.Column("context_sentence", sa.String(length=1000), nullable=True),
        sa.Column("source_url", sa.String(length=2048), nullable=True),
        sa.Column("source_timestamp_seconds", sa.Integer(), nullable=True),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_occurrences")),
        sa.ForeignKeyConstraint(
            ["term_id"],
            ["terms.id"],
            name=op.f("fk_occurrences_term_id_terms"),
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "source_timestamp_seconds >= 0",
            name=op.f("ck_occurrences_source_timestamp_non_negative"),
        ),
    )
    op.create_index(op.f("ix_occurrences_term_id"), "occurrences", ["term_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_occurrences_term_id"), table_name="occurrences")
    op.drop_table("occurrences")
    op.drop_table("terms")
