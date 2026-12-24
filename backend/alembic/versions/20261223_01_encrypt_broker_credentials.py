"""encrypt broker credentials stored in plaintext

Revision ID: 20261223_01
Revises: 20261218_01
Create Date: 2026-12-23

Only rows marked "default" (plaintext) are converted, so it is safe to repeat.
Upgrade and downgrade need the same ENCRYPTION_KEY.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from shared.crypto import KEY_ID, LEGACY_KEY_ID, decrypt_secret, encrypt_secret

revision: str = "20261223_01"
down_revision: Union[str, None] = "20261218_01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_COLUMNS = (
    "encrypted_access_token",
    "encrypted_refresh_token",
    "encrypted_api_key",
    "encrypted_api_secret",
)
_TABLE = sa.table(
    "api_credentials",
    sa.column("id"),
    sa.column("encryption_key_id"),
    *(sa.column(name, sa.LargeBinary) for name in _COLUMNS),
)


def _convert(from_id: str, to_id: str, convert) -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.select(_TABLE).where(_TABLE.c.encryption_key_id == from_id)).mappings().all()
    for row in rows:
        values = {name: convert(row[name]) for name in _COLUMNS if row[name] is not None}
        bind.execute(
            _TABLE.update().where(_TABLE.c.id == row["id"]).values(encryption_key_id=to_id, **values)
        )


def upgrade() -> None:
    _convert(LEGACY_KEY_ID, KEY_ID, lambda value: encrypt_secret(value.decode()))


def downgrade() -> None:
    _convert(KEY_ID, LEGACY_KEY_ID, lambda value: decrypt_secret(value, KEY_ID).encode())
