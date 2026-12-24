import sys
import unittest
from contextlib import asynccontextmanager
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from alembic.script import ScriptDirectory

from shared import schema

HEAD = ScriptDirectory.from_config(schema._config()).get_current_head()


def _engine(state):
    conn = MagicMock()
    conn.run_sync = AsyncMock(return_value=state)

    @asynccontextmanager
    async def connect():
        yield conn

    return MagicMock(connect=connect)


class EnsureSchemaTests(unittest.IsolatedAsyncioTestCase):
    async def _run(self, has_tables, revision):
        """Returns (error message or None, upgrade mock)."""
        with patch.object(schema.command, "upgrade") as upgrade:
            try:
                await schema.ensure_schema(_engine((has_tables, revision)))
            except RuntimeError as exc:
                return str(exc), upgrade
            return None, upgrade

    async def test_empty_database_gets_all_migrations(self):
        error, upgrade = await self._run(False, None)
        self.assertIsNone(error)
        upgrade.assert_called_once()
        self.assertEqual(upgrade.call_args.args[1], "head")

    async def test_current_database_starts_unchanged(self):
        error, upgrade = await self._run(True, HEAD)
        self.assertIsNone(error)
        upgrade.assert_not_called()

    async def test_database_behind_is_refused_with_commands(self):
        error, upgrade = await self._run(True, "20261223_01")
        for text in ("20261223_01", HEAD, "make database_backup", "make database_upgrade"):
            self.assertIn(text, error)
        self.assertNotIn("stamp", error)
        upgrade.assert_not_called()

    async def test_unrecorded_database_is_refused_with_commands_in_order(self):
        error, upgrade = await self._run(True, None)
        # Stamping the latest revision would leave broker credentials in plaintext
        steps = ["make database_backup", "alembic stamp 20261218_01", "make database_upgrade", "alembic check"]
        positions = [error.index(step) for step in steps]
        self.assertEqual(positions, sorted(positions))
        upgrade.assert_not_called()


class MigrationHistoryTests(unittest.TestCase):
    def test_history_is_one_line_from_the_baseline(self):
        script = ScriptDirectory.from_config(schema._config())
        self.assertEqual(script.get_bases(), ["20260811_00"])
        self.assertEqual(len(script.get_heads()), 1)


if __name__ == "__main__":
    unittest.main()
