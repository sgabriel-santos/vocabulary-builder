"""prática de frases: rodadas, termos sorteados, tentativas e chamadas de avaliação

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-09 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0006"
down_revision: str | Sequence[str] | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_OPERATION_V5 = "operation IN ('enrich_term', 'enrich_term_repair', 'synthesize_speech')"
_OPERATION_V6 = (
    "operation IN ('enrich_term', 'enrich_term_repair', 'synthesize_speech',"
    " 'evaluate_sentence', 'evaluate_sentence_repair')"
)
_RECORDING_ALL_OR_NONE = (
    "(recording_id IS NULL AND recording_mime_type IS NULL"
    " AND recording_size_bytes IS NULL AND recorded_at IS NULL)"
    " OR (recording_id IS NOT NULL AND recording_mime_type IS NOT NULL"
    " AND recording_size_bytes IS NOT NULL AND recorded_at IS NOT NULL)"
)


def _replace_operation_check(expression: str) -> None:
    op.drop_constraint(op.f("ck_provider_call_logs_operation"), "provider_call_logs", type_="check")
    op.create_check_constraint(
        op.f("ck_provider_call_logs_operation"), "provider_call_logs", expression
    )


def upgrade() -> None:
    op.create_table(
        "practice_rounds",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_practice_rounds")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_practice_rounds_user_id_users"),
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        op.f("ix_practice_rounds_user_id_created_at"),
        "practice_rounds",
        ["user_id", "created_at"],
        unique=False,
    )

    op.create_table(
        "practice_round_terms",
        sa.Column("round_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.Column("term_id", sa.Uuid(), nullable=True),
        sa.Column("term_text", sa.String(length=200), nullable=False),
        sa.PrimaryKeyConstraint("round_id", "position", name=op.f("pk_practice_round_terms")),
        sa.ForeignKeyConstraint(
            ["round_id"],
            ["practice_rounds.id"],
            name=op.f("fk_practice_round_terms_round_id_practice_rounds"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["term_id"],
            ["terms.id"],
            name=op.f("fk_practice_round_terms_term_id_terms"),
            ondelete="SET NULL",
        ),
        sa.UniqueConstraint(
            "round_id", "term_id", name=op.f("uq_practice_round_terms_round_id_term_id")
        ),
        sa.CheckConstraint(
            "position BETWEEN 1 AND 4", name=op.f("ck_practice_round_terms_position_range")
        ),
    )
    op.create_index(
        op.f("ix_practice_round_terms_term_id"), "practice_round_terms", ["term_id"], unique=False
    )

    op.create_table(
        "practice_attempts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("round_id", sa.Uuid(), nullable=False),
        sa.Column("text", sa.String(length=400), nullable=False),
        sa.Column("evaluation", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("naturalness", sa.String(length=16), nullable=False),
        sa.Column("suggested_text", sa.Text(), nullable=False),
        sa.Column("prompt_version", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("recording_id", sa.Uuid(), nullable=True),
        sa.Column("recording_mime_type", sa.String(length=32), nullable=True),
        sa.Column("recording_size_bytes", sa.Integer(), nullable=True),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_practice_attempts")),
        sa.ForeignKeyConstraint(
            ["round_id"],
            ["practice_rounds.id"],
            name=op.f("fk_practice_attempts_round_id_practice_rounds"),
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("recording_id", name=op.f("uq_practice_attempts_recording_id")),
        sa.CheckConstraint(
            "naturalness IN ('natural', 'awkward', 'forced')",
            name=op.f("ck_practice_attempts_naturalness"),
        ),
        sa.CheckConstraint(
            _RECORDING_ALL_OR_NONE, name=op.f("ck_practice_attempts_recording_all_or_none")
        ),
    )
    op.create_index(
        op.f("ix_practice_attempts_round_id_created_at"),
        "practice_attempts",
        ["round_id", "created_at"],
        unique=False,
    )

    _replace_operation_check(_OPERATION_V6)


def downgrade() -> None:
    op.execute("DELETE FROM provider_call_logs WHERE operation LIKE 'evaluate_sentence%'")
    _replace_operation_check(_OPERATION_V5)

    op.drop_index(op.f("ix_practice_attempts_round_id_created_at"), table_name="practice_attempts")
    op.drop_table("practice_attempts")
    op.drop_index(op.f("ix_practice_round_terms_term_id"), table_name="practice_round_terms")
    op.drop_table("practice_round_terms")
    op.drop_index(op.f("ix_practice_rounds_user_id_created_at"), table_name="practice_rounds")
    op.drop_table("practice_rounds")
