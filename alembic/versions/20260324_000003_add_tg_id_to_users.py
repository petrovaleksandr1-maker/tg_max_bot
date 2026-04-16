"""add tg_id to users

Revision ID: 20260324_000003
Revises: 20260323_000002
Create Date: 2026-03-24 17:56:30.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "20260324_000003"
down_revision = "20260323_000002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("tg_id", sa.BigInteger(), nullable=True))
    op.create_index("ix_users_tg_id", "users", ["tg_id"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_users_tg_id", table_name="users")
    op.drop_column("users", "tg_id")
