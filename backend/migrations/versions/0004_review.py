"""revisão espaçada: cartões, histórico, configurações de revisão e sentido das frases da IA

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-06 00:20:16.417693

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SETTINGS = (
    # (coluna, tipo, padrão, mínimo, máximo)
    ("desired_retention", sa.Numeric(precision=3, scale=2), "0.90", "0.80", "0.97"),
    ("new_cards_per_day", sa.SmallInteger(), "10", "0", "50"),
    ("reviews_per_day", sa.SmallInteger(), "100", "10", "500"),
    ("mastered_stability_days", sa.SmallInteger(), "60", "14", "365"),
    ("leech_lapses", sa.SmallInteger(), "5", "2", "20"),
)

# RF-002: todo termo que já chegou a `ready` ganha cartão novo. O enriquecimento existir é o
# sinal (cobre `failed`/`pending` reprocessando); `unrecognized` apagou o seu. `term_ready_at`
# vem do primeiro processamento `ready`, para o backlog não contar como recente (RN-008).
_BACKFILL_CARDS = """
INSERT INTO cards (id, user_id, term_id, skill, phase, step, due_at, reps, lapses,
                   front_cursor, suspended, term_ready_at, version, created_at, updated_at)
SELECT gen_random_uuid(), t.user_id, t.id, 'meaning', 'learning', 0, now(), 0, 0, 0, false,
       COALESCE((SELECT min(l.created_at) FROM provider_call_logs l
                 WHERE l.term_id = t.id AND l.processing_outcome = 'ready'), t.created_at),
       1, now(), now()
FROM terms t
WHERE t.status <> 'unrecognized'
  AND EXISTS (SELECT 1 FROM term_enrichments e WHERE e.term_id = t.id)
"""


def _timestamp(name: str) -> sa.Column[sa.DateTime]:
    return sa.Column(
        name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
    )


def _counter(name: str, default: str = "0") -> sa.Column[sa.Integer]:
    return sa.Column(name, sa.Integer(), server_default=default, nullable=False)


def upgrade() -> None:
    op.create_table(
        "cards",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("term_id", sa.Uuid(), nullable=False),
        sa.Column("skill", sa.String(length=16), server_default="meaning", nullable=False),
        sa.Column("phase", sa.String(length=16), server_default="learning", nullable=False),
        sa.Column("step", sa.SmallInteger(), server_default="0", nullable=True),
        sa.Column("stability", sa.Float(), nullable=True),
        sa.Column("difficulty", sa.Float(), nullable=True),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_review_at", sa.DateTime(timezone=True), nullable=True),
        _counter("reps"),
        _counter("lapses"),
        _counter("front_cursor"),
        sa.Column("suspended", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("term_ready_at", sa.DateTime(timezone=True), nullable=False),
        _counter("version", "1"),
        _timestamp("created_at"),
        _timestamp("updated_at"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cards")),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_cards_user_id_users"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["term_id"], ["terms.id"], name=op.f("fk_cards_term_id_terms"), ondelete="CASCADE"
        ),
        sa.UniqueConstraint("term_id", "skill", name=op.f("uq_cards_term_id_skill")),
        sa.CheckConstraint("skill IN ('meaning')", name=op.f("ck_cards_skill")),
        sa.CheckConstraint(
            "phase IN ('learning', 'review', 'relearning')", name=op.f("ck_cards_phase")
        ),
        sa.CheckConstraint("reps >= 0", name=op.f("ck_cards_reps_non_negative")),
        sa.CheckConstraint("lapses >= 0", name=op.f("ck_cards_lapses_non_negative")),
        sa.CheckConstraint("front_cursor >= 0", name=op.f("ck_cards_front_cursor_non_negative")),
    )
    op.create_index(
        "ix_cards_user_id_due_at",
        "cards",
        ["user_id", "due_at"],
        unique=False,
        postgresql_where=sa.text("NOT suspended"),
    )

    op.create_table(
        "review_logs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("card_id", sa.Uuid(), nullable=False),
        sa.Column("rating", sa.String(length=8), nullable=False),
        sa.Column("rating_source", sa.String(length=8), nullable=False),
        sa.Column("exercise_type", sa.String(length=24), nullable=False),
        sa.Column("front_kind", sa.String(length=16), nullable=True),
        sa.Column("front_ref_id", sa.Uuid(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("was_new", sa.Boolean(), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("state_before", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("state_after", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("card_version_after", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_review_logs")),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_review_logs_user_id_users"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["card_id"], ["cards.id"], name=op.f("fk_review_logs_card_id_cards"), ondelete="CASCADE"
        ),
        sa.CheckConstraint(
            "rating IN ('again', 'hard', 'good', 'easy')", name=op.f("ck_review_logs_rating")
        ),
        sa.CheckConstraint(
            "rating_source IN ('user', 'auto')", name=op.f("ck_review_logs_rating_source")
        ),
        sa.CheckConstraint(
            "exercise_type IN ('recognition')", name=op.f("ck_review_logs_exercise_type")
        ),
        sa.CheckConstraint(
            "front_kind IN ('occurrence', 'ai_sentence')", name=op.f("ck_review_logs_front_kind")
        ),
        sa.CheckConstraint(
            "duration_ms >= 0", name=op.f("ck_review_logs_duration_ms_non_negative")
        ),
    )
    op.create_index("ix_review_logs_user_id_reviewed_at", "review_logs", ["user_id", "reviewed_at"])
    op.create_index("ix_review_logs_card_id_reviewed_at", "review_logs", ["card_id", "reviewed_at"])

    for column, type_, default, low, high in _SETTINGS:
        op.add_column(
            "user_settings", sa.Column(column, type_, server_default=default, nullable=False)
        )
        op.create_check_constraint(
            op.f(f"ck_user_settings_{column}_range"),
            "user_settings",
            f"{column} BETWEEN {low} AND {high}",
        )

    op.add_column("example_sentences", sa.Column("sense_index", sa.SmallInteger(), nullable=True))
    op.create_check_constraint(
        op.f("ck_example_sentences_sense_index_non_negative"),
        "example_sentences",
        "sense_index >= 0",
    )

    op.execute(_BACKFILL_CARDS)


def downgrade() -> None:
    op.drop_constraint(
        op.f("ck_example_sentences_sense_index_non_negative"), "example_sentences", type_="check"
    )
    op.drop_column("example_sentences", "sense_index")

    for column, *_ in reversed(_SETTINGS):
        op.drop_constraint(op.f(f"ck_user_settings_{column}_range"), "user_settings", type_="check")
        op.drop_column("user_settings", column)

    op.drop_index("ix_review_logs_card_id_reviewed_at", table_name="review_logs")
    op.drop_index("ix_review_logs_user_id_reviewed_at", table_name="review_logs")
    op.drop_table("review_logs")
    op.drop_index(
        "ix_cards_user_id_due_at", table_name="cards", postgresql_where=sa.text("NOT suspended")
    )
    op.drop_table("cards")
