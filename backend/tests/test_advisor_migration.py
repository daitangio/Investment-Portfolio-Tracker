import importlib.util
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import sqlalchemy as sa

MIGRATION_PATH = (
    Path(__file__).resolve().parents[1]
    / "alembic/versions/20261218_01_add_advisor_chat_history.py"
)
SPEC = importlib.util.spec_from_file_location("advisor_history_migration", MIGRATION_PATH)
migration = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(migration)


class AdvisorMigrationTests(unittest.TestCase):
    def setUp(self):
        self.op = MagicMock()
        self.inspector = MagicMock()

    def _upgrade(self, tables, columns=()):
        self.inspector.get_table_names.return_value = tables
        self.inspector.get_columns.return_value = list(columns)
        with (
            patch.object(migration.sa, "inspect", return_value=self.inspector),
            patch.object(migration, "op", self.op),
        ):
            migration.upgrade()

    def _downgrade(self, tables, columns=()):
        self.inspector.get_table_names.return_value = tables
        self.inspector.get_columns.return_value = list(columns)
        with (
            patch.object(migration.sa, "inspect", return_value=self.inspector),
            patch.object(migration, "op", self.op),
        ):
            migration.downgrade()

    def test_fresh_database_creates_table_with_provider(self):
        self._upgrade(tables=[])

        self.op.create_table.assert_called_once()
        call = self.op.create_table.call_args
        self.assertEqual(call.args[0], "advisor_conversations")
        columns = {
            column.name: column
            for column in call.args[1:]
            if isinstance(column, sa.Column)
        }
        provider = columns["provider"]
        self.assertFalse(provider.nullable)
        self.assertEqual(provider.server_default.arg, "mistral")
        self.assertIn("messages", columns)
        self.op.add_column.assert_not_called()
        self.op.execute.assert_not_called()
        self.op.alter_column.assert_not_called()

    def test_legacy_table_adds_backfills_and_constrains_provider(self):
        self._upgrade(
            tables=["advisor_conversations"],
            columns=[{"name": "id"}, {"name": "messages"}],
        )

        self.op.create_table.assert_not_called()
        self.op.add_column.assert_called_once()
        added = self.op.add_column.call_args.args[1]
        self.assertEqual(added.name, "provider")
        self.assertTrue(added.nullable)
        statement = str(self.op.execute.call_args.args[0])
        self.assertIn("UPDATE advisor_conversations SET provider = 'mistral'", statement)
        self.assertIn("provider IS NULL OR provider = ''", statement)
        self.op.alter_column.assert_called_once()
        self.assertEqual(
            self.op.alter_column.call_args.kwargs["server_default"], "mistral"
        )
        self.assertFalse(self.op.alter_column.call_args.kwargs["nullable"])

    def test_existing_provider_column_is_not_added_twice(self):
        self._upgrade(
            tables=["advisor_conversations"],
            columns=[{"name": "id"}, {"name": "provider"}],
        )

        self.op.add_column.assert_not_called()
        self.op.execute.assert_called_once()
        self.op.alter_column.assert_called_once()

    def test_downgrade_drops_only_provider_and_preserves_table(self):
        self._downgrade(
            tables=["advisor_conversations"],
            columns=[{"name": "id"}, {"name": "provider"}],
        )

        self.op.drop_column.assert_called_once_with("advisor_conversations", "provider")
        self.op.drop_table.assert_not_called()

    def test_downgrade_missing_table_is_noop(self):
        self._downgrade(tables=[])
        self.op.drop_column.assert_not_called()
        self.op.drop_table.assert_not_called()


if __name__ == "__main__":
    unittest.main()
