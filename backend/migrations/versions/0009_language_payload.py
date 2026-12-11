"""payload por idioma: definition_en vira definition; remove o padrão das colunas de idioma

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-10 14:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0009"
down_revision: str | Sequence[str] | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_RENAME_SENSES = """
UPDATE term_enrichments SET payload = jsonb_set(
    payload,
    '{{senses}}',
    (
        SELECT jsonb_agg(
            CASE WHEN s ? '{old}'
                THEN (s - '{old}') || jsonb_build_object('{new}', s->'{old}')
                ELSE s END
        )
        FROM jsonb_array_elements(payload->'senses') s
    )
)
WHERE payload ? 'senses'
  AND jsonb_typeof(payload->'senses') = 'array'
  AND jsonb_array_length(payload->'senses') > 0
"""


def upgrade() -> None:
    op.execute(sa.text(_RENAME_SENSES.format(old="definition_en", new="definition")))
    op.alter_column("terms", "language", server_default=None)
    op.alter_column("practice_rounds", "language", server_default=None)


def downgrade() -> None:
    op.alter_column("practice_rounds", "language", server_default="en")
    op.alter_column("terms", "language", server_default="en")
    op.execute(sa.text(_RENAME_SENSES.format(old="definition", new="definition_en")))
    op.execute(
        sa.text(
            """
            UPDATE term_enrichments SET payload = jsonb_set(
                payload,
                '{senses}',
                (
                    SELECT jsonb_agg(s - 'definition_pt')
                    FROM jsonb_array_elements(payload->'senses') s
                )
            )
            WHERE payload ? 'senses'
              AND jsonb_typeof(payload->'senses') = 'array'
              AND jsonb_array_length(payload->'senses') > 0
            """
        )
    )
