"""Add stores

Revision ID: 8b2d5e7f1a34
Revises:
Create Date: 2026-12-28
"""

import sqlalchemy as sa
from alembic import op

revision = "8b2d5e7f1a34"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "store",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.Column("rev", sa.BigInteger(), nullable=False),
        sa.Column("updated_by", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.BigInteger(), nullable=False),
    )


def downgrade():
    op.drop_table("store")
