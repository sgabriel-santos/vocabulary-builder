"""tradução das frases de contexto: fila própria e operações no log de chamadas

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-25 10:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0012"
down_revision: str | Sequence[str] | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_OPERATION_V10 = (
    "operation IN ('enrich_term', 'enrich_term_repair', 'synthesize_speech',"
    " 'evaluate_sentence', 'evaluate_sentence_repair', 'distractors', 'distractors_repair',"
    " 'gap_sentence', 'gap_sentence_repair')"
)
_OPERATION_V12 = (
    "operation IN ('enrich_term', 'enrich_term_repair', 'synthesize_speech',"
    " 'evaluate_sentence', 'evaluate_sentence_repair', 'distractors', 'distractors_repair',"
    " 'gap_sentence', 'gap_sentence_repair', 'translate_context', 'translate_context_repair')"
)
_STATUS = "status IN ('pending', 'generating', 'ready', 'failed')"


def _replace_check(table: str, name: str, expression: str) -> None:
    op.drop_constraint(op.f(name), table, type_="check")
    op.create_check_constraint(op.f(name), table, expression)


def upgrade() -> None:
    op.create_table(
        "occurrence_translations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("occurrence_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("processing_id", sa.Uuid(), nullable=True),
        sa.Column("failed_days", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column("last_error_code", sa.String(length=64), nullable=True),
        sa.Column("translation_pt", sa.String(length=2000), nullable=True),
        sa.Column("model", sa.String(length=64), nullable=True),
        sa.Column("prompt_version", sa.String(length=32), nullable=True),
        sa.Column("ready_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.PrimaryKeyConstraint("id", name=op.f("pk_occurrence_translations")),
        sa.ForeignKeyConstraint(
            ["occurrence_id"],
            ["occurrences.id"],
            name=op.f("fk_occurrence_translations_occurrence_id_occurrences"),
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("occurrence_id", name=op.f("uq_occurrence_translations_occurrence_id")),
        sa.CheckConstraint(_STATUS, name=op.f("ck_occurrence_translations_status")),
        sa.CheckConstraint(
            "failed_days >= 0",
            name=op.f("ck_occurrence_translations_failed_days_non_negative"),
        ),
        sa.CheckConstraint(
            "status <> 'ready' OR translation_pt IS NOT NULL",
            name=op.f("ck_occurrence_translations_ready_has_translation"),
        ),
    )
    op.create_index(
        "ix_occurrence_translations_queue",
        "occurrence_translations",
        ["occurrence_id"],
        postgresql_where=sa.text("status = 'pending'"),
    )
    _replace_check("provider_call_logs", "ck_provider_call_logs_operation", _OPERATION_V12)


def downgrade() -> None:
    op.execute(
        "DELETE FROM provider_call_logs WHERE operation IN"
        " ('translate_context', 'translate_context_repair')"
    )
    _replace_check("provider_call_logs", "ck_provider_call_logs_operation", _OPERATION_V10)
    op.drop_index("ix_occurrence_translations_queue", table_name="occurrence_translations")
    op.drop_table("occurrence_translations")
