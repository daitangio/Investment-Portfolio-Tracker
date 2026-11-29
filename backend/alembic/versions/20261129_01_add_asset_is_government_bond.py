"""add assets.is_government_bond flag for the 12.5% Italian gov-bond tax rate

Revision ID: 20261129_01
Revises: 20261128_03
Create Date: 2026-11-29
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "20261129_01"
down_revision: Union[str, None] = "20261128_03"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "assets",
        sa.Column("is_government_bond", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    # Backfill pre-existing BOND assets with the same name heuristic the ISP
    # importers use (shared.assets.is_government_bond_name), so the 12.5% rate
    # applies without re-importing.
    from shared.assets import is_government_bond_name

    bind = op.get_bind()
    rows = bind.execute(
        sa.text("SELECT id, name FROM assets WHERE asset_class = 'BOND'")
    ).fetchall()
    for asset_id, name in rows:
        if is_government_bond_name(name):
            bind.execute(
                sa.text("UPDATE assets SET is_government_bond = true WHERE id = :id"),
                {"id": asset_id},
            )


def downgrade() -> None:
    op.drop_column("assets", "is_government_bond")
