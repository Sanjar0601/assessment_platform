"""add function_params to task

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-13
"""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("task", sa.Column("function_params", sa.String(512), nullable=True))


def downgrade() -> None:
    op.drop_column("task", "function_params")
