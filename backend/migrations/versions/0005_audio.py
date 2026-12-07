"""áudio dos termos e das frases: clips (áudio e fila), autoplay e chamadas de TTS

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-07 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0005"
down_revision: str | Sequence[str] | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_OPERATION_V3 = "operation IN ('enrich_term', 'enrich_term_repair')"
_OPERATION_V5 = "operation IN ('enrich_term', 'enrich_term_repair', 'synthesize_speech')"


def _timestamp(name: str) -> sa.Column[sa.DateTime]:
    return sa.Column(
        name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
    )


def _replace_operation_check(expression: str) -> None:
    op.drop_constraint(op.f("ck_provider_call_logs_operation"), "provider_call_logs", type_="check")
    op.create_check_constraint(
        op.f("ck_provider_call_logs_operation"), "provider_call_logs", expression
    )


def upgrade() -> None:
    # Sem backfill: a reconciliação do worker cria as linhas do backlog (RF-003).
    op.create_table(
        "audio_clips",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("voice", sa.String(length=64), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("text_hash", sa.LargeBinary(), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="pending", nullable=False),
        sa.Column("attempts", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column("processing_id", sa.Uuid(), nullable=True),
        sa.Column("queued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ready_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("size_bytes", sa.Integer(), nullable=True),
        sa.Column("mime_type", sa.String(length=32), nullable=True),
        sa.Column("last_error_code", sa.String(length=64), nullable=True),
        _timestamp("created_at"),
        _timestamp("updated_at"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audio_clips")),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_audio_clips_user_id_users"), ondelete="CASCADE"
        ),
        sa.UniqueConstraint(
            "user_id", "voice", "text_hash", name=op.f("uq_audio_clips_user_id_voice_text_hash")
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'generating', 'ready', 'failed')",
            name=op.f("ck_audio_clips_status"),
        ),
        sa.CheckConstraint("attempts BETWEEN 0 AND 3", name=op.f("ck_audio_clips_attempts_range")),
    )
    op.create_index(
        "ix_audio_clips_queue",
        "audio_clips",
        ["queued_at", "id"],
        unique=False,
        postgresql_where=sa.text("status = 'pending'"),
    )

    for column in ("autoplay_term", "autoplay_sentence"):
        op.add_column(
            "user_settings",
            sa.Column(column, sa.Boolean(), server_default=sa.text("false"), nullable=False),
        )

    op.add_column("provider_call_logs", sa.Column("input_characters", sa.Integer(), nullable=True))
    _replace_operation_check(_OPERATION_V5)


def downgrade() -> None:
    op.execute("DELETE FROM provider_call_logs WHERE operation = 'synthesize_speech'")
    _replace_operation_check(_OPERATION_V3)
    op.drop_column("provider_call_logs", "input_characters")

    for column in ("autoplay_sentence", "autoplay_term"):
        op.drop_column("user_settings", column)

    op.drop_index(
        "ix_audio_clips_queue",
        table_name="audio_clips",
        postgresql_where=sa.text("status = 'pending'"),
    )
    op.drop_table("audio_clips")
