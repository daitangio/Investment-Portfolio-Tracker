import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy.dialects import postgresql

from shared.assets import get_or_create_asset, get_or_create_asset_by_isin, guess_asset_class, is_etc_description
from shared.models import Asset


class FakeResult:
    def __init__(self, asset):
        self._asset = asset

    def scalar_one_or_none(self):
        return self._asset


class FakeSession:
    """Records the lookup query and returns a preset asset (or None)."""

    def __init__(self, existing=None):
        self.existing = existing
        self.queries: list[str] = []
        self.added: list[Asset] = []

    async def execute(self, query):
        self.queries.append(str(query.compile(dialect=postgresql.dialect())))
        return FakeResult(self.existing)

    def add(self, obj):
        self.added.append(obj)

    async def flush(self):
        pass


class AssetResolutionTests(unittest.IsolatedAsyncioTestCase):
    async def test_equity_lookup_is_scoped_to_currency(self):
        db = FakeSession()
        asset = await get_or_create_asset(db, "CBA", "aud")

        self.assertIn("assets.currency", db.queries[0])
        self.assertEqual(asset.currency, "AUD")
        self.assertEqual(asset.asset_class, "EQUITY")
        self.assertEqual(db.added, [asset])

    async def test_crypto_lookup_ignores_currency_and_is_quoted_in_usd(self):
        db = FakeSession()
        asset = await get_or_create_asset(db, "BTC", "AUD", "CRYPTO")

        self.assertNotIn("assets.currency =", db.queries[0])
        self.assertEqual(asset.currency, "USD")

    async def test_existing_asset_is_reused(self):
        existing = Asset(symbol="CBA", name="CBA", asset_class="EQUITY", currency="AUD")
        db = FakeSession(existing)

        asset = await get_or_create_asset(db, "CBA", "AUD")

        self.assertIs(asset, existing)
        self.assertEqual(db.added, [])

    async def test_optional_fields_are_set_on_create(self):
        db = FakeSession()
        asset = await get_or_create_asset(db, "VTI", "USD", "ETF", name="Vanguard Total", isin=None, cusip="922908769")

        self.assertEqual(asset.name, "Vanguard Total")
        self.assertEqual(asset.cusip, "922908769")
        self.assertIsNone(asset.isin)


class IsinAssetResolutionTests(unittest.IsolatedAsyncioTestCase):
    async def test_creates_asset_keyed_by_isin(self):
        db = FakeSession()
        asset = await get_or_create_asset_by_isin(db, "IT0003128367", "ENEL", "EQUITY", exchange="MTA")

        self.assertEqual(asset.symbol, "IT0003128367")
        self.assertEqual(asset.isin, "IT0003128367")
        self.assertEqual(asset.asset_class, "EQUITY")
        self.assertEqual(asset.exchange, "MTA")
        self.assertEqual(db.added, [asset])

    async def test_reimport_updates_stale_class_and_exchange(self):
        # ENEL imported before the classification fix sits as ETF/ETFPLUS;
        # re-importing the snapshot must correct it to EQUITY/MTA.
        existing = Asset(symbol="IT0003128367", isin="IT0003128367", name="ENEL",
                         asset_class="ETF", exchange="ETFPLUS", currency="EUR")
        db = FakeSession(existing)

        asset = await get_or_create_asset_by_isin(db, "IT0003128367", "ENEL", "EQUITY", exchange="MTA")

        self.assertIs(asset, existing)
        self.assertEqual(asset.asset_class, "EQUITY")
        self.assertEqual(asset.exchange, "MTA")
        self.assertEqual(db.added, [])

    async def test_reimport_with_same_class_leaves_row_untouched(self):
        existing = Asset(symbol="IE00B1YZSC51", isin="IE00B1YZSC51", name="ISHARES CORE MSCI EU",
                         asset_class="ETF", exchange="ETFPLUS", currency="EUR")
        db = FakeSession(existing)

        asset = await get_or_create_asset_by_isin(db, "IE00B1YZSC51", "ISHARES CORE MSCI EU", "ETF", exchange="ETFPLUS")

        self.assertIs(asset, existing)
        self.assertEqual(asset.asset_class, "ETF")
        self.assertEqual(asset.exchange, "ETFPLUS")

    async def test_none_exchange_does_not_wipe_existing(self):
        existing = Asset(symbol="IT0005622128", isin="IT0005622128", name="BTP 15OT27",
                         asset_class="BOND", exchange="MOT", currency="EUR")
        db = FakeSession(existing)

        asset = await get_or_create_asset_by_isin(db, "IT0005622128", "BTP 15OT27", "BOND")

        self.assertEqual(asset.exchange, "MOT")

    async def test_guessed_class_leaves_existing_asset_unchanged(self):
        for known, exchange, guess, guess_exchange in (
            ("EQUITY", "MTA", "ETF", "ETFPLUS"),
            ("ETF", "ETFPLUS", "EQUITY", "MTA"),
            ("BOND", "MOT", "EQUITY", "MTA"),
        ):
            existing = Asset(symbol="IT0003128367", isin="IT0003128367", name="X",
                             asset_class=known, exchange=exchange, currency="EUR")
            asset = await get_or_create_asset_by_isin(
                FakeSession(existing), "IT0003128367", "X", guess, exchange=guess_exchange, class_is_guess=True)

            self.assertIs(asset, existing)
            self.assertEqual((asset.asset_class, asset.exchange), (known, exchange))

    async def test_guessed_class_is_used_for_a_new_asset(self):
        db = FakeSession()
        asset = await get_or_create_asset_by_isin(
            db, "IT0003153415", "SNAM SPA", "EQUITY", exchange="MTA", class_is_guess=True)

        self.assertEqual((asset.asset_class, asset.exchange), ("EQUITY", "MTA"))
        self.assertEqual(db.added, [asset])


class GuessAssetClassTests(unittest.TestCase):
    def test_italian_isin_is_a_share_and_others_are_funds(self):
        self.assertEqual(guess_asset_class("IT0003128367", "ENEL"), "EQUITY")
        self.assertEqual(guess_asset_class("IE00B1YZSC51", "ISHARES CORE MSCI EU"), "ETF")
        self.assertEqual(guess_asset_class("IE00B579F325", "INVESCO PHYSICAL GOL"), "ETC")
        self.assertEqual(guess_asset_class("", None), "ETF")


class IsEtcDescriptionTests(unittest.TestCase):
    def test_physical_commodity_matches(self):
        self.assertTrue(is_etc_description("INVESCO PHYSICAL GOLD"))

    def test_standalone_etc_token_matches(self):
        self.assertTrue(is_etc_description("WisdomTree Physical Gold ETC"))
        self.assertTrue(is_etc_description("Xtrackers II Gold ETN"))

    def test_plain_etf_does_not_match(self):
        self.assertFalse(is_etc_description("ISHARES CORE MSCI WORLD ETF"))
        self.assertFalse(is_etc_description("IWDA"))

    def test_empty_and_none_do_not_match(self):
        self.assertFalse(is_etc_description(""))
        self.assertFalse(is_etc_description(None))


if __name__ == "__main__":
    unittest.main()
