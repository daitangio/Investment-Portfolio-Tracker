"""rebase to EUR: add *_eur transaction columns

Revision ID: 20261128_01
Revises: 20260811_01
Create Date: 2026-11-28
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "20261128_01"
down_revision: Union[str, None] = "20260811_01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("transactions", sa.Column("fx_rate_to_eur", sa.Numeric(20, 10), nullable=True))
    op.add_column("transactions", sa.Column("net_amount_eur", sa.Numeric(28, 10), nullable=True))
    op.add_column("transactions", sa.Column("price_per_unit_eur", sa.Numeric(28, 10), nullable=True))
    # AU/US tax machinery: tables are empty and their engines are removed by this change.
    op.drop_table("tax_lots")
    op.drop_table("tax_year_settings")


def downgrade() -> None:
    # Dropped tax tables are restored from the pre-migration pg_dump (design.md rollback).
    op.drop_column("transactions", "price_per_unit_eur")
    op.drop_column("transactions", "net_amount_eur")
    op.drop_column("transactions", "fx_rate_to_eur")
