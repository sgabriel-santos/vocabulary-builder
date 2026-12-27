"""lembretes: valores permitidos de horário e tipo de aviso

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-27 10:00:00.000000

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0015"
down_revision: str | Sequence[str] | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_check_constraint(
        op.f("ck_reminder_slots_slot"), "reminder_slots", "slot IN ('reminder', 'streak')"
    )
    op.create_check_constraint(
        op.f("ck_reminder_slots_kind"),
        "reminder_slots",
        "kind IN ('first_word', 'daily', 'streak', 'comeback')",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_reminder_slots_kind"), "reminder_slots", type_="check")
    op.drop_constraint(op.f("ck_reminder_slots_slot"), "reminder_slots", type_="check")
