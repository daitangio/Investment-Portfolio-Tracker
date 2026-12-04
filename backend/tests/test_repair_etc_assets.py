import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy.dialects import postgresql

from scripts.repair_etc_assets import reclassify_etc_assets
from shared.models import Asset


class _FakeScalars:
    def __init__(self, rows):
        self._rows = rows

    def __iter__(self):
        return iter(self._rows)


class _FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def scalars(self):
        return _FakeScalars(self._rows)


class _FakeSession:
    def __init__(self, assets):
        self._assets = assets
        self.queries: list[str] = []
        self.commits = 0

    async def execute(self, query):
        self.queries.append(str(query.compile(dialect=postgresql.dialect())))
        return _FakeResult(self._assets)

    async def commit(self):
        self.commits += 1


class ReclassifyEtcAssetsTests(unittest.IsolatedAsyncioTestCase):
    def _assets(self):
        return [
            Asset(symbol="IE00B4NDSA12", isin="IE00B4NDSA12", name="INVESCO PHYSICAL GOLD",
                  asset_class="ETF", exchange="ETFPLUS", currency="EUR"),
            Asset(symbol="IE00B1YZSC51", isin="IE00B1YZSC51", name="ISHARES CORE MSCI EU",
                  asset_class="ETF", exchange="ETFPLUS", currency="EUR"),
            Asset(symbol="IT0003128367", isin="IT0003128367", name="ENEL",
                  asset_class="EQUITY", exchange="MTA", currency="EUR"),
        ]

    async def test_only_etc_heuristic_matches_are_reclassified(self):
        assets = self._assets()
        db = _FakeSession(assets)
        candidates = await reclassify_etc_assets(db, apply=True)
        self.assertEqual([a.symbol for a in candidates], ["IE00B4NDSA12"])
        self.assertEqual(assets[0].asset_class, "ETC")
        self.assertEqual(assets[0].exchange, "ETFPLUS")  # unchanged
        self.assertEqual(assets[1].asset_class, "ETF")    # plain ETF untouched
        self.assertEqual(assets[2].asset_class, "EQUITY")
        self.assertEqual(db.commits, 1)

    async def test_dry_run_changes_nothing_and_does_not_commit(self):
        assets = self._assets()
        db = _FakeSession(assets)
        candidates = await reclassify_etc_assets(db, apply=False)
        self.assertEqual(len(candidates), 1)
        self.assertEqual(assets[0].asset_class, "ETF")
        self.assertEqual(db.commits, 0)

    async def test_rerun_is_a_noop(self):
        assets = self._assets()
        db = _FakeSession(assets)
        await reclassify_etc_assets(db, apply=True)
        # second run: the gold asset is already ETC, so the ETF query no longer matches it
        db2 = _FakeSession([a for a in assets if a.asset_class == "ETF"])
        candidates = await reclassify_etc_assets(db2, apply=True)
        self.assertEqual(candidates, [])


if __name__ == "__main__":
    unittest.main()
