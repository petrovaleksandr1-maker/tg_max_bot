from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20260322_000001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("max_id", sa.String(length=64), nullable=False, unique=True, index=True),
        sa.Column("master_photo_url", sa.String(length=512), nullable=True),
        sa.Column("balance_shots", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_free_used", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("referred_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("successful_payments", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "generations",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False, index=True),
        sa.Column("s3_url", sa.String(length=512), nullable=False),
        sa.Column("prompt", sa.String(length=2048), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, index=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("generations")
    op.drop_table("users")
