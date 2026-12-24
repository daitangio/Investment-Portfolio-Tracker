import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.repair_equity_assets import restore_equity_assets
from shared.models import Asset


class _FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def scalars(self):
        return self

    def all(self):
        return self._rows


class _FakeSession:
    """records: (asset, raw_data) pairs, newest first, as the query orders them."""

    def __init__(self, records, owners=("u1", "u2")):
        self.records = records
        self.owners = list(owners)
        self.commits = 0

    async def execute(self, query):
        if len(query.column_descriptions) == 2:
            return _FakeResult([r for r in self.records if r[0].asset_class == "ETF"])
        return _FakeResult(self.owners)

    async def commit(self):
        self.commits += 1


def _asset(isin, name, cls="ETF", exchange="ETFPLUS"):
    return Asset(id=f"id-{isin}", symbol=isin, isin=isin, name=name,
                 asset_class=cls, exchange=exchange, currency="EUR")


class RestoreEquityAssetsTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.enel = _asset("IT0003128367", "ENEL")
        self.dax = _asset("LU0274211480", "X DAX 1C")
        self.db = _FakeSession([
            (self.enel, {"asset_class": "EQUITY"}),
            (self.dax, {"asset_class": "ETF"}),
        ])
        patcher = patch("scripts.repair_equity_assets.cache_invalidate_user", AsyncMock())
        self.invalidate = patcher.start()
        self.addCleanup(patcher.stop)

    async def test_dry_run_lists_and_changes_nothing(self):
        self.assertEqual(await restore_equity_assets(self.db, apply=False), [self.enel])
        self.assertEqual((self.enel.asset_class, self.enel.exchange), ("ETF", "ETFPLUS"))
        self.assertEqual(self.db.commits, 0)
        self.invalidate.assert_not_awaited()

    async def test_apply_restores_the_share_only_and_clears_owner_caches(self):
        self.assertEqual(await restore_equity_assets(self.db, apply=True), [self.enel])
        self.assertEqual((self.enel.asset_class, self.enel.exchange), ("EQUITY", "MTA"))
        self.assertEqual((self.dax.asset_class, self.dax.exchange), ("ETF", "ETFPLUS"))
        self.assertEqual(self.db.commits, 1)
        self.assertEqual([c.args for c in self.invalidate.await_args_list], [("u1",), ("u2",)])

    async def test_second_run_is_a_noop(self):
        await restore_equity_assets(self.db, apply=True)
        self.invalidate.reset_mock()
        self.assertEqual(await restore_equity_assets(self.db, apply=True), [])
        self.assertEqual(self.db.commits, 1)
        self.invalidate.assert_not_awaited()

    async def test_records_marked_as_guesses_are_not_evidence(self):
        guess = {"asset_class": "EQUITY", "class_is_guess": True}
        fund = _asset("IT0000000001", "ITALIAN FUND")
        db = _FakeSession([
            (fund, guess),
            (self.enel, guess), (self.enel, {"asset_class": "EQUITY", "class_is_guess": False}),
        ])
        self.assertEqual(await restore_equity_assets(db, apply=False), [self.enel])

    async def test_newest_record_decides(self):
        db = _FakeSession([(self.dax, {"asset_class": "ETF"}), (self.dax, {"asset_class": "EQUITY"})])
        self.assertEqual(await restore_equity_assets(db, apply=False), [])


if __name__ == "__main__":
    unittest.main()
