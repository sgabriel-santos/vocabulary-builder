"""escada de exercícios: revisão do enriquecimento, distratores, frases de lacuna, campos do log

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-16 10:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0010"
down_revision: str | Sequence[str] | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_OPERATION_V6 = (
    "operation IN ('enrich_term', 'enrich_term_repair', 'synthesize_speech',"
    " 'evaluate_sentence', 'evaluate_sentence_repair')"
)
_OPERATION_V10 = (
    "operation IN ('enrich_term', 'enrich_term_repair', 'synthesize_speech',"
    " 'evaluate_sentence', 'evaluate_sentence_repair', 'distractors', 'distractors_repair',"
    " 'gap_sentence', 'gap_sentence_repair')"
)
_EXERCISE_V4 = "exercise_type IN ('recognition')"
_EXERCISE_V10 = "exercise_type IN ('multiple_choice', 'listening', 'recognition', 'gap')"
_STATUS = "status IN ('pending', 'generating', 'ready', 'failed')"


def _replace_check(table: str, name: str, expression: str) -> None:
    op.drop_constraint(op.f(name), table, type_="check")
    op.create_check_constraint(op.f(name), table, expression)


def _material_columns() -> list[sa.Column]:  # type: ignore[type-arg]
    return [
        sa.Column("enrichment_revision", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("attempts", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column("processing_id", sa.Uuid(), nullable=True),
        sa.Column("queued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_error_code", sa.String(length=64), nullable=True),
        sa.Column("model", sa.String(length=64), nullable=True),
        sa.Column("prompt_version", sa.String(length=32), nullable=True),
    ]


def _timestamps() -> list[sa.Column]:  # type: ignore[type-arg]
    return [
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
    ]


def upgrade() -> None:
    op.add_column(
        "terms",
        sa.Column("enrichment_revision", sa.Integer(), server_default="0", nullable=False),
    )

    op.create_table(
        "term_distractors",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("term_id", sa.Uuid(), nullable=False),
        *_material_columns(),
        sa.Column("options", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("ready_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_term_distractors")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_term_distractors_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["term_id"],
            ["terms.id"],
            name=op.f("fk_term_distractors_term_id_terms"),
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("term_id", name=op.f("uq_term_distractors_term_id")),
        sa.CheckConstraint(_STATUS, name=op.f("ck_term_distractors_status")),
        sa.CheckConstraint("attempts >= 0", name=op.f("ck_term_distractors_attempts_non_negative")),
    )
    op.create_index(
        "ix_term_distractors_queue",
        "term_distractors",
        ["queued_at", "id"],
        postgresql_where=sa.text("status = 'pending'"),
    )

    op.create_table(
        "gap_sentences",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("card_id", sa.Uuid(), nullable=False),
        *_material_columns(),
        sa.Column("sense_index", sa.SmallInteger(), nullable=True),
        sa.Column("text", sa.String(length=300), nullable=True),
        sa.Column("parts", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("other_forms", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("translation_pt", sa.String(length=300), nullable=True),
        sa.Column("translation_highlight", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("ready_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_gap_sentences")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_gap_sentences_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["card_id"],
            ["cards.id"],
            name=op.f("fk_gap_sentences_card_id_cards"),
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(_STATUS, name=op.f("ck_gap_sentences_status")),
        sa.CheckConstraint("attempts >= 0", name=op.f("ck_gap_sentences_attempts_non_negative")),
        sa.CheckConstraint(
            "sense_index >= 0", name=op.f("ck_gap_sentences_sense_index_non_negative")
        ),
    )
    op.create_index(
        "ix_gap_sentences_queue",
        "gap_sentences",
        ["queued_at", "id"],
        postgresql_where=sa.text("status = 'pending'"),
    )
    op.create_index(
        "ix_gap_sentences_card_unused",
        "gap_sentences",
        ["card_id"],
        postgresql_where=sa.text("used_at IS NULL"),
    )

    op.add_column(
        "review_logs",
        sa.Column("switched", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column("review_logs", sa.Column("suggested_rating", sa.String(length=8), nullable=True))
    op.add_column(
        "review_logs",
        sa.Column("answer", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column("review_logs", sa.Column("hint_used", sa.Boolean(), nullable=True))
    op.add_column("review_logs", sa.Column("gap_sentence_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f("fk_review_logs_gap_sentence_id_gap_sentences"),
        "review_logs",
        "gap_sentences",
        ["gap_sentence_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_check_constraint(
        op.f("ck_review_logs_suggested_rating"),
        "review_logs",
        "suggested_rating IN ('again', 'hard', 'good', 'easy')",
    )
    _replace_check("review_logs", "ck_review_logs_exercise_type", _EXERCISE_V10)
    _replace_check("provider_call_logs", "ck_provider_call_logs_operation", _OPERATION_V10)


def downgrade() -> None:
    op.execute(
        "DELETE FROM provider_call_logs WHERE operation IN"
        " ('distractors', 'distractors_repair', 'gap_sentence', 'gap_sentence_repair')"
    )
    _replace_check("provider_call_logs", "ck_provider_call_logs_operation", _OPERATION_V6)
    op.execute("UPDATE review_logs SET exercise_type = 'recognition'")
    _replace_check("review_logs", "ck_review_logs_exercise_type", _EXERCISE_V4)
    op.drop_constraint(op.f("ck_review_logs_suggested_rating"), "review_logs", type_="check")
    op.drop_constraint(
        op.f("fk_review_logs_gap_sentence_id_gap_sentences"), "review_logs", type_="foreignkey"
    )
    for column in ("gap_sentence_id", "hint_used", "answer", "suggested_rating", "switched"):
        op.drop_column("review_logs", column)
    op.drop_index("ix_gap_sentences_card_unused", table_name="gap_sentences")
    op.drop_index("ix_gap_sentences_queue", table_name="gap_sentences")
    op.drop_table("gap_sentences")
    op.drop_index("ix_term_distractors_queue", table_name="term_distractors")
    op.drop_table("term_distractors")
    op.drop_column("terms", "enrichment_revision")
