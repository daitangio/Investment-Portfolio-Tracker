"""rebase to EUR: drop legacy AUD/USD valuation columns

Revision ID: 20261128_02
Revises: 20261128_01
Create Date: 2026-11-28

IMPORTANT: run backend/scripts/rebase_aud_to_eur.py after revision 20261128_01
and BEFORE this revision, so the frozen EUR values are populated before the
AUD columns are dropped.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "20261128_02"
down_revision: Union[str, None] = "20261128_01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_column("transactions", "fx_rate_to_aud")
    op.drop_column("transactions", "net_amount_aud")
    op.drop_column("transactions", "price_per_unit_aud")
    op.drop_column("transactions", "net_amount_usd")
    op.drop_column("transactions", "fx_rate_to_usd")


def downgrade() -> None:
    op.add_column("transactions", sa.Column("fx_rate_to_aud", sa.Numeric(20, 10), nullable=True))
    op.add_column("transactions", sa.Column("net_amount_aud", sa.Numeric(28, 10), nullable=True))
    op.add_column("transactions", sa.Column("price_per_unit_aud", sa.Numeric(28, 10), nullable=True))
    op.add_column("transactions", sa.Column("net_amount_usd", sa.Numeric(28, 10), nullable=True))
    op.add_column("transactions", sa.Column("fx_rate_to_usd", sa.Numeric(20, 10), nullable=True, server_default="1.0"))
