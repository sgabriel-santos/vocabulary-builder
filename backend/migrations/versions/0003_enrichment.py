"""enriquecimento por IA: fila em terms, enriquecimento, frases, configurações e chamadas

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-03 14:35:20.729910

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_STATUS_V2 = "status IN ('pending', 'enriching', 'ready', 'failed')"
_STATUS_V3 = "status IN ('pending', 'enriching', 'ready', 'failed', 'unrecognized')"


def _timestamp(name: str) -> sa.Column[sa.DateTime]:
    return sa.Column(
        name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
    )


def _flag(name: str) -> sa.Column[sa.Boolean]:
    return sa.Column(name, sa.Boolean(), server_default=sa.text("false"), nullable=False)


def upgrade() -> None:
    op.drop_constraint(op.f("ck_terms_status"), "terms", type_="check")
    op.create_check_constraint(op.f("ck_terms_status"), "terms", _STATUS_V3)

    op.add_column("terms", sa.Column("queued_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("terms", sa.Column("processing_id", sa.Uuid(), nullable=True))
    op.add_column("terms", _flag("reprocess_requested"))
    op.add_column("terms", _flag("text_confirmed"))
    op.add_column("terms", sa.Column("merge_target_id", sa.Uuid(), nullable=True))
    op.add_column("terms", _flag("new_context_pending"))
    op.add_column(
        "terms", sa.Column("spelling_corrected_from", sa.String(length=200), nullable=True)
    )
    op.create_foreign_key(
        op.f("fk_terms_merge_target_id_terms"),
        "terms",
        "terms",
        ["merge_target_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_terms_queue",
        "terms",
        ["queued_at", "id"],
        unique=False,
        postgresql_where=sa.text("status = 'pending'"),
    )
    # Backlog da E1 entra na fila na ordem de captura (RF-001, RN-013).
    op.execute("UPDATE terms SET queued_at = created_at WHERE status = 'pending'")

    op.add_column("occurrences", sa.Column("sense_index", sa.SmallInteger(), nullable=True))
    op.create_check_constraint(
        op.f("ck_occurrences_sense_index_non_negative"), "occurrences", "sense_index >= 0"
    )

    op.create_table(
        "term_enrichments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("term_id", sa.Uuid(), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("model", sa.String(length=64), nullable=False),
        sa.Column("prompt_version", sa.String(length=32), nullable=False),
        _flag("edited_by_user"),
        _timestamp("created_at"),
        _timestamp("updated_at"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_term_enrichments")),
        sa.ForeignKeyConstraint(
            ["term_id"],
            ["terms.id"],
            name=op.f("fk_term_enrichments_term_id_terms"),
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("term_id", name=op.f("uq_term_enrichments_term_id")),
    )

    op.create_table(
        "example_sentences",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("term_id", sa.Uuid(), nullable=False),
        sa.Column("text", sa.String(length=300), nullable=False),
        sa.Column("translation_pt", sa.String(length=300), nullable=True),
        sa.Column("origin", sa.String(length=16), nullable=False),
        sa.Column("position", sa.SmallInteger(), nullable=True),
        _timestamp("created_at"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_example_sentences")),
        sa.ForeignKeyConstraint(
            ["term_id"],
            ["terms.id"],
            name=op.f("fk_example_sentences_term_id_terms"),
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "origin IN ('ai_generated', 'user_written')", name=op.f("ck_example_sentences_origin")
        ),
    )
    op.create_index(
        op.f("ix_example_sentences_term_id"), "example_sentences", ["term_id"], unique=False
    )

    op.create_table(
        "user_settings",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("cefr_level", sa.String(length=2), server_default="B1", nullable=False),
        sa.Column("interests", sa.String(length=500), nullable=True),
        sa.Column(
            "daily_cost_limit_usd",
            sa.Numeric(precision=4, scale=2),
            server_default="0.50",
            nullable=False,
        ),
        _timestamp("updated_at"),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_user_settings")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_user_settings_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "cefr_level IN ('A1', 'A2', 'B1', 'B2', 'C1', 'C2')",
            name=op.f("ck_user_settings_cefr_level"),
        ),
        sa.CheckConstraint(
            "daily_cost_limit_usd >= 0 AND daily_cost_limit_usd <= 10.00",
            name=op.f("ck_user_settings_daily_cost_limit_range"),
        ),
    )

    op.create_table(
        "provider_call_logs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("term_id", sa.Uuid(), nullable=True),
        sa.Column("processing_id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("model", sa.String(length=64), nullable=False),
        sa.Column("operation", sa.String(length=24), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("estimated_cost_usd", sa.Numeric(precision=12, scale=8), nullable=False),
        sa.Column("success", sa.Boolean(), nullable=False),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.String(length=500), nullable=True),
        sa.Column("processing_outcome", sa.String(length=16), nullable=True),
        _timestamp("created_at"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_provider_call_logs")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_provider_call_logs_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["term_id"],
            ["terms.id"],
            name=op.f("fk_provider_call_logs_term_id_terms"),
            ondelete="SET NULL",
        ),
        sa.CheckConstraint(
            "operation IN ('enrich_term', 'enrich_term_repair')",
            name=op.f("ck_provider_call_logs_operation"),
        ),
        sa.CheckConstraint(
            "processing_outcome IN ('ready', 'unrecognized', 'failed')",
            name=op.f("ck_provider_call_logs_processing_outcome"),
        ),
    )
    op.create_index(
        op.f("ix_provider_call_logs_user_id_created_at"),
        "provider_call_logs",
        ["user_id", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_provider_call_logs_user_id_created_at"), table_name="provider_call_logs")
    op.drop_table("provider_call_logs")
    op.drop_table("user_settings")
    op.drop_index(op.f("ix_example_sentences_term_id"), table_name="example_sentences")
    op.drop_table("example_sentences")
    op.drop_table("term_enrichments")

    op.drop_constraint(
        op.f("ck_occurrences_sense_index_non_negative"), "occurrences", type_="check"
    )
    op.drop_column("occurrences", "sense_index")

    op.drop_index(
        "ix_terms_queue", table_name="terms", postgresql_where=sa.text("status = 'pending'")
    )
    op.drop_constraint(op.f("fk_terms_merge_target_id_terms"), "terms", type_="foreignkey")
    op.drop_column("terms", "spelling_corrected_from")
    op.drop_column("terms", "new_context_pending")
    op.drop_column("terms", "merge_target_id")
    op.drop_column("terms", "text_confirmed")
    op.drop_column("terms", "reprocess_requested")
    op.drop_column("terms", "processing_id")
    op.drop_column("terms", "queued_at")

    # `unrecognized` não existe na versão anterior; `failed` é o estado mais próximo.
    op.execute("UPDATE terms SET status = 'failed' WHERE status = 'unrecognized'")
    op.drop_constraint(op.f("ck_terms_status"), "terms", type_="check")
    op.create_check_constraint(op.f("ck_terms_status"), "terms", _STATUS_V2)
