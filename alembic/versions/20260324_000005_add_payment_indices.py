"""add provider_payment_id index

Revision ID: 20260324_000005
Revises: 20260324_000004
Create Date: 2026-03-24 19:37:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "20260324_000005"
down_revision = "20260324_000004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "ix_payments_provider_payment_id",
        "payments",
        ["provider_payment_id"],
        unique=False,
    )



def downgrade() -> None:
    op.drop_index("ix_payments_provider_payment_id", table_name="payments")
