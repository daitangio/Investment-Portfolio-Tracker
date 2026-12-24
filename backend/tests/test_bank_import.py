import sys
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from database import get_db
from main import app
from shared.auth import get_current_user

ACC_1 = "11111111-1111-1111-1111-111111111111"
ACC_2 = "22222222-2222-2222-2222-222222222222"
FOREIGN = "33333333-3333-3333-3333-333333333333"
UNKNOWN = "44444444-4444-4444-4444-444444444444"

CSV = (
    b"TransferWise ID,Date,Amount,Currency,Description\n"
    b"T1,01-12-2026,1000.00,EUR,Salary\n"
    b"T2,02-12-2026,-250.00,EUR,Rent\n"
    b"T3,03-12-2026,-10.50,EUR,Coffee\n"
)


class _FakeDb:
    """Answers the two queries the import makes: account by owner, hashes by account."""

    def __init__(self):
        self.owners = {ACC_1: "u1", ACC_2: "u1", FOREIGN: "u2"}
        self.rows = []

    async def execute(self, stmt):
        params = list(stmt.compile().params.values())
        account_id = next(p for p in params if p in self.owners or p == UNKNOWN)
        result = MagicMock()
        if "FROM accounts" in str(stmt):
            owned = self.owners.get(account_id) in params
            result.scalar_one_or_none.return_value = SimpleNamespace(id=account_id) if owned else None
        else:
            hashes = [r.import_hash for r in self.rows if r.account_id == account_id]
            result.fetchall.return_value = [(h,) for h in hashes]
            result.scalars.return_value.all.return_value = hashes
        return result

    def add(self, row):
        self.rows.append(row)

    async def commit(self):
        hashes = [r.import_hash for r in self.rows]
        assert len(hashes) == len(set(hashes)), "import_hash is unique across accounts"


class BankImportTests(unittest.TestCase):
    def setUp(self):
        self.db = _FakeDb()
        app.dependency_overrides[get_db] = lambda: self.db
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id="u1")
        self.addCleanup(app.dependency_overrides.clear)
        patcher = patch("routers.bank_import.cache_invalidate_user", AsyncMock())
        self.invalidate = patcher.start()
        self.addCleanup(patcher.stop)
        self.client = TestClient(app)

    def _upload(self, account_id=ACC_1, path="bank-import", content=CSV):
        return self.client.post(
            f"/api/v1/{path}/upload",
            files={"file": ("wise.csv", content, "text/csv")},
            data={"institution": "wise", "account_id": account_id},
        )

    def _confirm(self, preview, account_id=ACC_1, hashes=None):
        rows = preview["transactions"]
        return self.client.post("/api/v1/bank-import/confirm", json={
            "account_id": account_id,
            "institution": preview["institution"],
            "import_hashes": [r["import_hash"] for r in rows] if hashes is None else hashes,
            "transactions": rows,
        })

    def test_preview_saves_nothing(self):
        preview = self._upload().json()
        self.assertEqual((preview["imported"], preview["duplicates"], preview["errors"]), (3, 0, 0))
        self.assertEqual(self.db.rows, [])

    def test_confirm_saves_unsigned_deposit_and_withdrawal(self):
        preview = self._upload().json()
        hashes = [r["import_hash"] for r in preview["transactions"][:2]]
        response = self._confirm(preview, hashes=hashes)

        self.assertEqual(response.json(), {"saved": 2, "skipped_duplicates": 0})
        deposit, withdrawal = self.db.rows
        self.assertEqual((deposit.transaction_type, deposit.net_amount_eur), ("DEPOSIT", Decimal("1000")))
        self.assertEqual((withdrawal.transaction_type, withdrawal.net_amount_eur), ("WITHDRAWAL", Decimal("250")))
        self.assertEqual(withdrawal.net_amount, Decimal("250"))
        self.assertEqual(deposit.transacted_at, datetime(2026, 12, 1, tzinfo=timezone.utc))
        self.assertEqual((deposit.user_id, deposit.account_id, deposit.source), ("u1", ACC_1, "BANK_IMPORT"))
        self.invalidate.assert_awaited_once_with("u1")

    def test_only_selected_rows_are_saved(self):
        preview = self._upload().json()
        self._confirm(preview, hashes=[preview["transactions"][1]["import_hash"]])
        self.assertEqual([r.notes for r in self.db.rows], ["Rent"])

    def test_repeated_confirm_and_preview_report_duplicates(self):
        preview = self._upload().json()
        self._confirm(preview)
        self.assertEqual(self._confirm(preview).json(), {"saved": 0, "skipped_duplicates": 3})
        self.assertEqual(len(self.db.rows), 3)

        again = self._upload().json()
        self.assertEqual((again["imported"], again["duplicates"]), (0, 3))
        self.assertEqual(again["transactions"], [])

    def test_same_statement_in_two_accounts(self):
        preview = self._upload().json()
        self.assertEqual(self._confirm(preview, ACC_1).json()["saved"], 3)
        self.assertEqual(self._upload(ACC_2).json()["duplicates"], 0)
        self.assertEqual(self._confirm(preview, ACC_2).json()["saved"], 3)

    def test_row_repeated_in_one_request_is_saved_once(self):
        preview = self._upload().json()
        preview["transactions"] = preview["transactions"][:1] * 2
        self.assertEqual(self._confirm(preview).json(), {"saved": 1, "skipped_duplicates": 1})

    def test_invalid_date_is_rejected(self):
        preview = self._upload().json()
        preview["transactions"][0]["date"] = "yesterday"
        self.assertEqual(self._confirm(preview).status_code, 422)
        self.assertEqual(self.db.rows, [])

    def test_accounts_of_others_are_not_found(self):
        preview = self._upload().json()
        for account_id in (FOREIGN, UNKNOWN, "not-a-uuid"):
            with self.subTest(account_id=account_id):
                self.assertEqual(self._upload(account_id).status_code, 404)
                self.assertEqual(self._confirm(preview, account_id).status_code, 404)
                self.assertEqual(self._upload(account_id, path="isp-import").status_code, 404)
        self.assertEqual(self.db.rows, [])


if __name__ == "__main__":
    unittest.main()
