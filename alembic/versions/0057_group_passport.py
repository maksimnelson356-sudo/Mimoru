"""GroupPassport table for cross-group user reputation.

Revision ID: 0057_group_passport
Revises: 0056_unique_active_ban_punishment
"""

import sqlalchemy as sa

from alembic import op

revision = "0057_group_passport"
down_revision = "0056_unique_active_ban_punishment"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "group_passports",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "user_telegram_id",
            sa.BigInteger(),
            nullable=False,
        ),
        sa.Column(
            "trusted_in_groups",
            sa.JSON(),
            nullable=False,
            server_default="[]",
        ),
        sa.Column("total_messages", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_warnings", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_mutes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_bans", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_complaints", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "total_deleted_messages", sa.Integer(), nullable=False, server_default="0"
        ),
        sa.Column("groups_known", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "cross_group_score", sa.Integer(), nullable=False, server_default="50"
        ),
        sa.Column(
            "cross_group_trust",
            sa.String(length=32),
            nullable=False,
            server_default="normal",
        ),
        sa.Column(
            "last_updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_group_passports")),
        sa.UniqueConstraint(
            "user_telegram_id", name=op.f("uq_group_passports_user_telegram_id")
        ),
    )
    op.create_index(
        op.f("ix_group_passports_user_telegram_id"),
        "group_passports",
        ["user_telegram_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_group_passports_user_telegram_id"),
        table_name="group_passports",
    )
    op.drop_table("group_passports")
