"""captura escrevendo em português: sentido pretendido na ocorrência e operações no log

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-30 10:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0019"
down_revision: str | Sequence[str] | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_OPERATION_V12 = (
    "operation IN ('enrich_term', 'enrich_term_repair', 'synthesize_speech',"
    " 'evaluate_sentence', 'evaluate_sentence_repair', 'distractors', 'distractors_repair',"
    " 'gap_sentence', 'gap_sentence_repair', 'translate_context', 'translate_context_repair')"
)
_OPERATION_V19 = (
    "operation IN ('enrich_term', 'enrich_term_repair', 'synthesize_speech',"
    " 'evaluate_sentence', 'evaluate_sentence_repair', 'distractors', 'distractors_repair',"
    " 'gap_sentence', 'gap_sentence_repair', 'translate_context', 'translate_context_repair',"
    " 'suggest_term', 'suggest_term_repair')"
)


def _replace_check(table: str, name: str, expression: str) -> None:
    op.drop_constraint(op.f(name), table, type_="check")
    op.create_check_constraint(op.f(name), table, expression)


def upgrade() -> None:
    op.add_column("occurrences", sa.Column("source_text_pt", sa.String(length=100), nullable=True))
    op.add_column(
        "occurrences", sa.Column("source_distinction_pt", sa.String(length=60), nullable=True)
    )
    op.create_check_constraint(
        op.f("ck_occurrences_distinction_requires_source_text"),
        "occurrences",
        "source_distinction_pt IS NULL OR source_text_pt IS NOT NULL",
    )
    _replace_check("provider_call_logs", "ck_provider_call_logs_operation", _OPERATION_V19)


def downgrade() -> None:
    op.execute(
        "DELETE FROM provider_call_logs WHERE operation IN ('suggest_term', 'suggest_term_repair')"
    )
    _replace_check("provider_call_logs", "ck_provider_call_logs_operation", _OPERATION_V12)
    op.drop_constraint(
        op.f("ck_occurrences_distinction_requires_source_text"), "occurrences", type_="check"
    )
    op.drop_column("occurrences", "source_distinction_pt")
    op.drop_column("occurrences", "source_text_pt")
