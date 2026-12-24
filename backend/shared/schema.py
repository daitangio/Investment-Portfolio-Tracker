"""Database schema check at startup. Alembic is the only way the schema changes."""
import asyncio
import logging
from pathlib import Path
from typing import Optional

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import AsyncEngine

logger = logging.getLogger(__name__)

# Last revision whose schema startup could create without recording it. Stamping a
# later one would skip 20261223_01, which encrypts broker credentials.
UNRECORDED_REVISION = "20261218_01"

_ALEMBIC = "docker compose run --rm backend python -m alembic"


def _config() -> Config:
    # Built without alembic.ini, so that migrations leave the server's logging alone
    config = Config()
    config.set_main_option("script_location", str(Path(__file__).resolve().parents[1] / "alembic"))
    return config


def _read_state(conn) -> tuple[bool, Optional[str]]:
    """(the database has application tables, recorded revision)"""
    tables = set(inspect(conn).get_table_names()) - {"alembic_version"}
    return bool(tables), MigrationContext.configure(conn).get_current_revision()


async def ensure_schema(engine: AsyncEngine) -> None:
    """Create the schema in an empty database; refuse to start on one that is not current."""
    config = _config()
    head = ScriptDirectory.from_config(config).get_current_head()
    async with engine.connect() as conn:
        has_tables, revision = await conn.run_sync(_read_state)

    if revision == head:
        return
    if revision is None and not has_tables:
        logger.info("Empty database: creating the schema at revision %s", head)
        # env.py calls asyncio.run, which needs a thread without a running event loop
        await asyncio.to_thread(command.upgrade, config, "head")
        return
    if revision is None:
        raise RuntimeError(
            f"The database has tables but no recorded revision; this version needs {head}. "
            "Nothing was changed. Back it up, record the revision, upgrade, then check the result:\n"
            "  make database_backup\n"
            f"  {_ALEMBIC} stamp {UNRECORDED_REVISION}\n"
            "  make database_upgrade\n"
            f"  {_ALEMBIC} check\n"
            "If the check reports differences, restore the backup. See 'Database upgrades' in README.md."
        )
    raise RuntimeError(
        f"The database is at revision {revision}; this version needs {head}. "
        "Nothing was changed. Back it up, then upgrade:\n"
        "  make database_backup\n"
        "  make database_upgrade\n"
        "See 'Database upgrades' in README.md."
    )
