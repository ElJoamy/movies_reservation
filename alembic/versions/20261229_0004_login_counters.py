"""Failed logins move to `rate_limit_counter`, which also knows the address.

Revision ID: 0004
Revises: 0003
"""

import sqlalchemy as sa

from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Only holds failures of the last minutes, so nothing has to be converted.
    op.drop_table("login_attempts")


def downgrade() -> None:
    op.create_table(
        "login_attempts",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, nullable=False),
        sa.Column("failed_attempts", sa.Integer, nullable=False),
        sa.Column("last_failed_at", sa.DateTime),
        sa.UniqueConstraint("user_id", name="uq_login_attempts_user_id"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["user.id"],
            name="fk_login_attempts_user_id",
            ondelete="CASCADE",
        ),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
    )
