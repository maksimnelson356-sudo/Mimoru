"""Unique active ban punishment per group/user.

Adds a partial unique index on punishments(group_id, user_telegram_id, kind)
where kind='ban' and active=true, preventing duplicate active bans for the same
user in the same group under concurrent join/enforcement scenarios.

Before creating the index, duplicate active bans are deactivated (keeping the
most recent one per group/user), otherwise the index creation fails with a
unique violation on existing data.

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
    # Deactivate duplicate active bans, keeping the most recent per group/user.
    op.execute(
        """
        DELETE FROM punishments
        WHERE id NOT IN (
            SELECT DISTINCT ON (group_id, user_telegram_id) id
            FROM punishments
            WHERE kind = 'ban' AND active = true
            ORDER BY group_id, user_telegram_id, created_at DESC
        )
        AND kind = 'ban' AND active = true
        """
    )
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
