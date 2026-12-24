"""drop unused tax tables left behind in some databases

Startup used to recreate missing tables, so tax_lots and tax_year_settings could
come back after 20261128_01 dropped them. No code uses them.

Revision ID: 20261224_01
Revises: 20261223_01
Create Date: 2026-12-24
"""
from typing import Sequence, Union

from alembic import op

revision: str = "20261224_01"
down_revision: Union[str, None] = "20261223_01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("DROP TABLE IF EXISTS tax_lots")
    op.execute("DROP TABLE IF EXISTS tax_year_settings")


def downgrade() -> None:
    pass
