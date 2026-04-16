"""add ozon order id to payments

Revision ID: 20260324_000004
Revises: 20260324_000003
Create Date: 2026-03-24 18:26:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "20260324_000004"
down_revision = "20260324_000003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("payments", sa.Column("ozon_order_id", sa.String(length=128), nullable=True))
    op.create_index("ix_payments_ozon_order_id", "payments", ["ozon_order_id"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_payments_ozon_order_id", table_name="payments")
    op.drop_column("payments", "ozon_order_id")
