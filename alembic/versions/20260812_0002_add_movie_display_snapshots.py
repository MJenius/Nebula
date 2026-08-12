"""Add bounded movie display snapshots.

Revision ID: 20260812_0002
Revises: 20260812_0001
Create Date: 2026-08-12
"""

from alembic import op
import sqlalchemy as sa


revision = "20260812_0002"
down_revision = "20260812_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table_name in ("watchlists", "diary_entries"):
        op.add_column(
            table_name,
            sa.Column("title", sa.String(length=255), nullable=True),
        )
        op.add_column(
            table_name,
            sa.Column("poster_path", sa.String(length=512), nullable=True),
        )
        op.add_column(
            table_name,
            sa.Column("release_year", sa.SmallInteger(), nullable=True),
        )


def downgrade() -> None:
    for table_name in ("diary_entries", "watchlists"):
        op.drop_column(table_name, "release_year")
        op.drop_column(table_name, "poster_path")
        op.drop_column(table_name, "title")
