"""add advisor conversation history provider metadata

Revision ID: 20261218_01
Revises: 20261129_01
Create Date: 2026-12-18

Handles databases where advisor_conversations was created by startup
create_all as well as databases where the table does not exist yet.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "20261218_01"
down_revision: Union[str, None] = "20261129_01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TABLE = "advisor_conversations"


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if _TABLE not in inspector.get_table_names():
        op.create_table(
            _TABLE,
            sa.Column("id", postgresql.UUID(as_uuid=False), nullable=False),
            sa.Column("user_id", postgresql.UUID(as_uuid=False), nullable=False),
            sa.Column("provider", sa.String(length=50), server_default="mistral", nullable=False),
            sa.Column("title", sa.String(length=255), nullable=True),
            sa.Column("messages", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column("total_input_tokens", sa.Integer(), nullable=False),
            sa.Column("total_output_tokens", sa.Integer(), nullable=False),
            sa.Column("last_active_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        return

    columns = {column["name"] for column in inspector.get_columns(_TABLE)}
    if "provider" not in columns:
        op.add_column(_TABLE, sa.Column("provider", sa.String(length=50), nullable=True))

    op.execute(
        sa.text(
            f"UPDATE {_TABLE} SET provider = 'mistral' "
            "WHERE provider IS NULL OR provider = ''"
        )
    )
    op.alter_column(
        _TABLE,
        "provider",
        existing_type=sa.String(length=50),
        server_default="mistral",
        nullable=False,
    )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if _TABLE not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns(_TABLE)}
    if "provider" in columns:
        op.drop_column(_TABLE, "provider")
