"""Unique active ban punishment per group/user.

Adds a partial unique index on punishments(group_id, user_telegram_id, kind)
where kind='ban' and active=true, preventing duplicate active bans for the same
user in the same group under concurrent join/enforcement scenarios.

Revision ID: 0056_unique_active_ban_punishment
Revises: 0055_add_group_member_is_bot
"""

import sqlalchemy as sa

from alembic import op

revision = "0056_unique_active_ban_punishment"
down_revision = "0055_add_group_member_is_bot"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "uq_punishments_active_ban_group_user",
        "punishments",
        ["group_id", "user_telegram_id", "kind"],
        unique=True,
        postgresql_where=sa.text("kind = 'ban' AND active = true"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_punishments_active_ban_group_user",
        table_name="punishments",
        postgresql_where=sa.text("kind = 'ban' AND active = true"),
    )
