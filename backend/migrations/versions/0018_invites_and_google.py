"""convites, identidade do Google e fluxo do login do Google

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-29 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0018"
down_revision: str | Sequence[str] | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "invites",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("note", sa.String(200), nullable=True),
        sa.Column("max_accounts", sa.Integer(), nullable=False),
        sa.Column("used_accounts", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("max_accounts >= 1", name=op.f("ck_invites_max_accounts_range")),
        sa.CheckConstraint(
            "used_accounts BETWEEN 0 AND max_accounts",
            name=op.f("ck_invites_used_accounts_range"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_invites")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_invites_token_hash")),
    )
    op.create_table(
        "google_flows",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("state", sa.String(64), nullable=True),
        sa.Column("nonce", sa.String(64), nullable=False),
        sa.Column("code_verifier", sa.String(128), nullable=False),
        sa.Column("invite_id", sa.Uuid(), nullable=True),
        sa.Column("return_to", sa.String(512), nullable=True),
        sa.Column("google_sub", sa.String(255), nullable=True),
        sa.Column("email", sa.String(320), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "num_nulls(google_sub, email) IN (0, 2)",
            name=op.f("ck_google_flows_identity_all_or_none"),
        ),
        sa.ForeignKeyConstraint(
            ["invite_id"],
            ["invites.id"],
            name=op.f("fk_google_flows_invite_id_invites"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_google_flows")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_google_flows_token_hash")),
    )
    op.create_index(op.f("ix_google_flows_expires_at"), "google_flows", ["expires_at"])

    op.alter_column("users", "password_hash", nullable=True)
    op.add_column("users", sa.Column("google_sub", sa.String(255), nullable=True))
    op.add_column("users", sa.Column("invite_id", sa.Uuid(), nullable=True))
    op.create_unique_constraint(op.f("uq_users_google_sub"), "users", ["google_sub"])
    op.create_foreign_key(
        op.f("fk_users_invite_id_invites"),
        "users",
        "invites",
        ["invite_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_check_constraint(
        op.f("ck_users_has_credential"),
        "users",
        "password_hash IS NOT NULL OR google_sub IS NOT NULL",
    )


def downgrade() -> None:
    google_only = op.get_bind().scalar(
        sa.text("SELECT count(*) FROM users WHERE password_hash IS NULL")
    )
    if google_only:
        raise RuntimeError(
            f"Downgrade da 0018 interrompido: {google_only} conta(s) sem senha, só com o Google."
            " Voltar apagaria a única forma de entrar nelas."
        )
    op.drop_constraint(op.f("ck_users_has_credential"), "users", type_="check")
    op.drop_constraint(op.f("fk_users_invite_id_invites"), "users", type_="foreignkey")
    op.drop_constraint(op.f("uq_users_google_sub"), "users", type_="unique")
    op.drop_column("users", "invite_id")
    op.drop_column("users", "google_sub")
    op.alter_column("users", "password_hash", nullable=False)
    op.drop_table("google_flows")
    op.drop_table("invites")
