"""Add is_bot flag to group_members

Revision ID: 0055_add_group_member_is_bot
Revises: 0054_drop_campaign_spam
"""

import sqlalchemy as sa

from alembic import op

revision = "0055_add_group_member_is_bot"
down_revision = "0054_drop_campaign_spam"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "group_members",
        sa.Column("is_bot", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_index(
        "ix_group_members_group_is_bot_present",
        "group_members",
        ["group_id", "is_bot", "is_present"],
    )


def downgrade() -> None:
    op.drop_index("ix_group_members_group_is_bot_present", table_name="group_members")
    op.drop_column("group_members", "is_bot")
