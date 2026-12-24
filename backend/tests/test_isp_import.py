import sys
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from services.isp_portfolio_import import (
    _section_asset_class,
    cash_import_hash,
    exchange_for_asset_class,
    looks_like_patrimonio,
    parse_it_number,
    parse_patrimonio,
    plan_confirm,
    scoped_hash,
    IspPreviewHolding,
)

SAMPLE = Path(__file__).resolve().parents[2] / "docs" / "intesa-sample" / "patrimonio.xlsx"


class ParseItNumberTests(unittest.TestCase):
    def test_italian_thousands_and_decimal(self):
        self.assertEqual(parse_it_number("40.912,25 €"), Decimal("40912.25"))
        self.assertEqual(parse_it_number("10.000"), Decimal("10000"))
        self.assertEqual(parse_it_number("101,039081 €"), Decimal("101.039081"))

    def test_negative_and_percent(self):
        self.assertEqual(parse_it_number("-148,91"), Decimal("-148.91"))
        self.assertEqual(parse_it_number("-1,47%"), Decimal("-1.47"))
        self.assertEqual(parse_it_number("(1.234,56 €)"), Decimal("-1234.56"))

    def test_plain_numeric_cell(self):
        self.assertEqual(parse_it_number(10595.12), Decimal("10595.12"))
        self.assertEqual(parse_it_number("10595.12"), Decimal("10595.12"))

    def test_empty_and_garbage(self):
        self.assertIsNone(parse_it_number(""))
        self.assertIsNone(parse_it_number(None))
        self.assertIsNone(parse_it_number("abc"))


class ParsePatrimonioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snapshot = parse_patrimonio(SAMPLE.read_bytes())

    def test_detects_sample_file(self):
        from services.isp_portfolio_import import _rows_from_excel
        self.assertTrue(looks_like_patrimonio(_rows_from_excel(SAMPLE.read_bytes())))
        self.assertFalse(looks_like_patrimonio([["a", "b"], ["1", "2"]]))

    def test_extracts_all_holdings_and_cash(self):
        s = self.snapshot
        self.assertEqual(len(s.holdings), 8)  # 6 BTP + 2 ETF
        self.assertEqual(s.cash_eur, Decimal("10595.12"))
        self.assertIsNotNone(s.deposit_account)
        self.assertIn("Deposito Amministrato", s.deposit_account)
        self.assertEqual(s.grand_total_eur, Decimal("40912.25"))

    def test_bond_row_normalized_to_eur_per_eur(self):
        btp = next(h for h in self.snapshot.holdings if h.isin == "IT0005622128")
        self.assertEqual(btp.asset_class, "BOND")
        self.assertEqual(btp.quantity, Decimal("10000"))
        self.assertEqual(btp.price_per_unit, Decimal("1.01039081"))
        self.assertEqual(btp.market_price_per_unit, Decimal("0.9955"))
        self.assertEqual(btp.market_value, Decimal("9955.00"))
        self.assertEqual(btp.mot_segment, "btp")
        # qty * price = market value, as the FIFO engine expects
        self.assertAlmostEqual(float(btp.quantity * btp.market_price_per_unit), 9955.0, places=4)

    def test_etf_row_keeps_per_unit_price(self):
        etf = next(h for h in self.snapshot.holdings if h.isin == "IE00B1YZSC51")
        self.assertEqual(etf.asset_class, "ETF")
        self.assertEqual(etf.quantity, Decimal("295"))
        self.assertEqual(etf.price_per_unit, Decimal("39.274983"))
        self.assertEqual(etf.market_price_per_unit, Decimal("41.49"))
        self.assertIsNone(etf.mot_segment)

    def test_all_isins_valid_and_hashes_stable(self):
        from services.isp_portfolio_import import ISIN_RE
        hashes = [h.import_hash for h in self.snapshot.holdings]
        for h in self.snapshot.holdings:
            self.assertRegex(h.isin, ISIN_RE)
        self.assertEqual(len(set(hashes)), 8)
        again = parse_patrimonio(SAMPLE.read_bytes())
        self.assertEqual([h.import_hash for h in again.holdings], hashes)

    def test_rejects_non_intesa_file(self):
        import io
        import openpyxl
        wb = openpyxl.Workbook()
        wb.active.append(["foo", "bar"])
        buf = io.BytesIO()
        wb.save(buf)
        with self.assertRaises(ValueError):
            parse_patrimonio(buf.getvalue())


HEADER = ["Descrizione", "ISIN", "Quantità", "Prezzo medio fiscale", "Prezzo Mercato",
          "Var %", "Data-Ora", "Utile-Perdite", "", "Controvalore di carico fiscale €", "Controvalore €"]


def _make_patrimonio_bytes(rows):
    import io
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


class SectionClassificationTests(unittest.TestCase):
    """The sheet's 'Totale ...' section totals classify each holding block:
    'Totale Azioni' holds equities (e.g. ENEL IT0003128367), not ETFPLUS funds."""

    ROWS = [
        HEADER,
        ["ENEL", "IT0003128367", "1.000", "6,245266 €", "9,362 €", "-0,57 %", "11.18.01", "49,91%", "3.116,73", "6.245,27", "9.362,00"],
        ["ENI ORD", "IT0003132476", "500", "13,32176 €", "23,88 €", "-1,14 %", "11.17.59", "79,26%", "5.279,12", "6.660,88", "11.940,00"],
        ["Totale Azioni", "", "", "", "", "", "", "82,56%", "24.897,20", "", "55.053,00"],
        HEADER,
        ["BTP 15OT27 2,70%", "IT0005622128", "10.000", "101,039081 €", "99,55 €", "0,02 %", "11.13.02", "1,22%", "243,85", "10.103,91", "9.955,00"],
        ["Totale Titoli di stato", "", "", "", "", "", "", "-1,02%", "-933,94", "", "90.282,82"],
        HEADER,
        ["ISHARES CORE MSCI EU", "IE00B1YZSC51", "295", "39,274983 €", "41,49 €", "5,61 %", "11.18.02", "", "0,00", "11.586,12", "12.239,55"],
        ["Totale ETF", "", "", "", "", "", "", "3,59%", "519,60", "", "14.984,80"],
        ["Liquidità", "", "", "", "", "", "", "", "Saldo totale", "3.812,96 €"],
    ]

    @classmethod
    def setUpClass(cls):
        cls.snapshot = parse_patrimonio(_make_patrimonio_bytes(cls.ROWS))

    def test_section_mapping(self):
        self.assertEqual(_section_asset_class("Totale Azioni"), "EQUITY")
        self.assertEqual(_section_asset_class("Totale Titoli di stato"), "BOND")
        self.assertEqual(_section_asset_class("Totale Obbligazioni"), "BOND")
        self.assertEqual(_section_asset_class("Totale ETF"), "ETF")
        self.assertEqual(_section_asset_class("Totale ETC/ETN"), "ETF")
        self.assertIsNone(_section_asset_class(None))
        self.assertIsNone(_section_asset_class("Totale Fondi"))

    def test_exchange_mapping(self):
        self.assertEqual(exchange_for_asset_class("BOND"), "MOT")
        self.assertEqual(exchange_for_asset_class("ETF"), "ETFPLUS")
        self.assertEqual(exchange_for_asset_class("ETC"), "ETFPLUS")
        self.assertEqual(exchange_for_asset_class("EQUITY"), "MTA")

    def test_azioni_section_classified_as_equity(self):
        enel = next(h for h in self.snapshot.holdings if h.isin == "IT0003128367")
        self.assertEqual(enel.asset_class, "EQUITY")
        self.assertEqual(enel.price_per_unit, Decimal("6.245266"))  # €/unit, not % of nominal
        self.assertEqual(enel.market_price_per_unit, Decimal("9.362"))
        self.assertIsNone(enel.mot_segment)
        eni = next(h for h in self.snapshot.holdings if h.isin == "IT0003132476")
        self.assertEqual(eni.asset_class, "EQUITY")

    def test_other_sections_keep_their_class(self):
        btp = next(h for h in self.snapshot.holdings if h.isin == "IT0005622128")
        self.assertEqual(btp.asset_class, "BOND")
        self.assertEqual(btp.price_per_unit, Decimal("1.01039081"))
        self.assertEqual(btp.mot_segment, "btp")
        etf = next(h for h in self.snapshot.holdings if h.isin == "IE00B1YZSC51")
        self.assertEqual(etf.asset_class, "ETF")
        self.assertEqual(etf.price_per_unit, Decimal("39.274983"))
        self.assertEqual(len(self.snapshot.holdings), 4)
        self.assertEqual(self.snapshot.cash_eur, Decimal("3812.96"))


class EtcClassificationTests(unittest.TestCase):
    """Rows in the ETF/ETC/ETN section whose description matches the ETC/ETN
    heuristic (e.g. INVESCO PHYSICAL GOLD) are classified ETC, not ETF."""

    ROWS = [
        HEADER,
        ["INVESCO PHYSICAL GOLD", "IE00B4NDSA12", "12", "95,12 €", "101,40 €", "6,62 %", "11.18.02", "", "0,00", "1.141,44", "1.216,80"],
        ["ISHARES CORE MSCI EU", "IE00B1YZSC51", "295", "39,274983 €", "41,49 €", "5,61 %", "11.18.02", "", "0,00", "11.586,12", "12.239,55"],
        ["Totale ETF/ETC/ETN", "", "", "", "", "", "", "6,10%", "1.737,11", "", "13.456,35"],
        ["Liquidità", "", "", "", "", "", "", "", "Saldo totale", "3.812,96 €"],
    ]

    @classmethod
    def setUpClass(cls):
        cls.snapshot = parse_patrimonio(_make_patrimonio_bytes(cls.ROWS))

    def test_etc_row_classified_as_etc_with_per_unit_price(self):
        gold = next(h for h in self.snapshot.holdings if h.isin == "IE00B4NDSA12")
        self.assertEqual(gold.asset_class, "ETC")
        self.assertEqual(gold.price_per_unit, Decimal("95.12"))  # €/unit, not ÷100
        self.assertEqual(exchange_for_asset_class(gold.asset_class), "ETFPLUS")

    def test_plain_etf_row_in_same_section_stays_etf(self):
        etf = next(h for h in self.snapshot.holdings if h.isin == "IE00B1YZSC51")
        self.assertEqual(etf.asset_class, "ETF")
        self.assertEqual(etf.price_per_unit, Decimal("39.274983"))


class UnrecognizedSectionTests(unittest.TestCase):
    """Without a recognized section total the class is evidence of a bond
    (fiscal value, name) or a guess from the ISIN, marked as such."""

    ROWS = [
        HEADER,
        ["ENEL", "IT0003128367", "1.000", "6,245266 €", "9,362 €", "-0,57 %", "11.18.01", "49,91%", "3.116,73", "6.245,27", "9.362,00"],
        ["ISHARES CORE MSCI EU", "IE00B1YZSC51", "295", "39,274983 €", "41,49 €", "5,61 %", "11.18.02", "", "0,00", "11.586,12", "12.239,55"],
        ["INVESCO PHYSICAL GOLD", "IE00B4NDSA12", "12", "95,12 €", "101,40 €", "6,62 %", "11.18.02", "", "0,00", "1.141,44", "1.216,80"],
        ["ACME 4% 2030", "XS1234567890", "10.000", "101,039081 €", "99,55 €", "0,02 %", "11.13.02", "1,22%", "243,85", "10.103,91", "9.955,00"],
        ["BTP 15OT27 2,70%", "IT0005622128", "10.000", "101,039081 €", "99,55 €", "0,02 %", "11.13.02", "1,22%", "243,85", "", "9.955,00"],
    ]

    def _classes(self, rows):
        return {h.isin: (h.asset_class, h.class_is_guess)
                for h in parse_patrimonio(_make_patrimonio_bytes(rows)).holdings}

    def test_class_and_guess_mark(self):
        expected = {
            "IT0003128367": ("EQUITY", True),
            "IE00B1YZSC51": ("ETF", True),
            "IE00B4NDSA12": ("ETC", True),
            "XS1234567890": ("BOND", False),
            "IT0005622128": ("BOND", False),
        }
        self.assertEqual(self._classes(self.ROWS + [["Totale Fondi"]]), expected)
        self.assertEqual(self._classes(self.ROWS), expected)  # no section total at all

    def test_recognized_section_is_not_a_guess(self):
        for rows in (SectionClassificationTests.ROWS, EtcClassificationTests.ROWS):
            self.assertFalse(any(guess for _cls, guess in self._classes(rows).values()))


class HashTests(unittest.TestCase):
    def test_scoped_hash_stable_per_account_distinct_across(self):
        a = scoped_hash("acct-1", "legacy")
        self.assertEqual(a, scoped_hash("acct-1", "legacy"))
        self.assertNotEqual(a, scoped_hash("acct-2", "legacy"))

    def test_cash_hash_depends_on_date(self):
        d1 = datetime(2026, 11, 26, tzinfo=timezone.utc)
        d2 = datetime(2026, 11, 27, tzinfo=timezone.utc)
        self.assertNotEqual(cash_import_hash(Decimal("100"), d1), cash_import_hash(Decimal("100"), d2))


class _FakeResult:
    def __init__(self, items):
        self._items = list(items)

    def scalar_one_or_none(self):
        return self._items[0] if self._items else None

    def scalars(self):
        return self

    def all(self):
        return self._items


class _FakeDb:
    """Minimal async session fake: queued execute() responses + recorded writes."""

    def __init__(self, responses):
        self._responses = list(responses)
        self.added = []
        self.executed = []
        self.committed = False

    async def execute(self, q):
        self.executed.append(q)
        return _FakeResult(self._responses.pop(0) if self._responses else [])

    def add(self, obj):
        self.added.append(obj)

    async def flush(self):
        for obj in self.added:
            if getattr(obj, "id", None) is None:
                obj.id = f"fake-{id(obj)}"

    async def commit(self):
        self.committed = True


class _FakeFX:
    async def get_eur_rate(self, ccy, on_date=None):
        assert ccy == "EUR"
        return Decimal("1.0")

    async def close(self):
        pass


class PreviewAndConfirmTests(unittest.IsolatedAsyncioTestCase):
    async def test_preview_enriches_eur(self):
        import services.isp_portfolio_import as mod
        orig = mod.FXService
        mod.FXService = lambda: _FakeFX()
        try:
            as_of = datetime(2026, 11, 26, tzinfo=timezone.utc)
            preview = await mod.preview_snapshot(SAMPLE.read_bytes(), as_of, account_id="acct-1")
        finally:
            mod.FXService = orig
        self.assertEqual(len(preview.holdings), 8)
        self.assertEqual(preview.fx_rate_to_eur, Decimal("1.0"))
        self.assertEqual(preview.cash_eur, Decimal("10595.12"))  # EUR-native, rate 1.0
        btp = next(h for h in preview.holdings if h.isin == "IT0005622128")
        self.assertEqual(btp.price_per_unit_eur, Decimal("1.01039081").quantize(Decimal("0.000001")))
        self.assertEqual(preview.duplicates, 0)

    async def test_confirm_replace_flow(self):
        import services.isp_portfolio_import as mod
        from shared.models import Account, Transaction, Price

        as_of = datetime(2026, 11, 26, tzinfo=timezone.utc)
        account = Account(id="acct-1", user_id="u1", name="ISP", account_type="BROKERAGE")
        existing_hashes = {"stale-hash", "dup-hash"}

        holdings = [
            mod.IspPreviewHolding(import_hash="dup-hash", isin="IT0005622128", description="BTP 15OT27 2,70%",
                                  asset_class="BOND", quantity=Decimal("10000"), price_per_unit=Decimal("1.01039081"),
                                  market_price_per_unit=Decimal("0.9955"), market_value=Decimal("9955.00"),
                                  fx_rate_to_eur=Decimal("1.0"), price_per_unit_eur=Decimal("1.010391"),
                                  market_value_eur=Decimal("9955.00")),
            mod.IspPreviewHolding(import_hash="new-hash", isin="IE00B1YZSC51", description="ISHARES CORE MSCI EU",
                                  asset_class="ETF", quantity=Decimal("295"), price_per_unit=Decimal("39.274983"),
                                  market_price_per_unit=Decimal("41.49"), market_value=Decimal("12239.55"),
                                  fx_rate_to_eur=Decimal("1.0"), price_per_unit_eur=Decimal("39.274983"),
                                  market_value_eur=Decimal("12239.55")),
        ]
        preview = mod.IspPreview(holdings=holdings, cash_eur=Decimal("10595.12"), cash_hash="cash-hash",
                                 fx_rate_to_eur=Decimal("1.0"),
                                 deposit_account=None, grand_total_eur=None, total_rows=28)

        # execute() call order: Account, existing hashes, [delete], per holding: Asset lookup, Price check
        db = _FakeDb([ [account], list(existing_hashes), [], [], [], [] ])
        result = await mod.confirm_snapshot(db, "u1", "acct-1", preview, as_of, {"dup-hash", "new-hash", "cash-hash"})

        self.assertEqual(result, {"saved": 2, "skipped_duplicates": 1, "deleted_stale": 1})
        self.assertTrue(db.committed)
        txns = [o for o in db.added if isinstance(o, Transaction)]
        prices = [o for o in db.added if isinstance(o, Price)]
        # 1 TRANSFER_IN inserted (dup skipped) + 1 DEPOSIT
        self.assertEqual(len(txns), 2)
        transfer = next(t for t in txns if t.transaction_type == "TRANSFER_IN")
        self.assertEqual(transfer.import_hash, "new-hash")
        self.assertEqual(transfer.source, "INTESA_SNAPSHOT")
        self.assertEqual(transfer.currency, "EUR")
        self.assertEqual(transfer.fx_rate_to_eur, Decimal("1.0"))
        self.assertEqual(transfer.transacted_at, as_of)
        self.assertEqual(transfer.net_amount_eur, (Decimal("295") * Decimal("39.274983")).quantize(Decimal("0.01")))
        deposit = next(t for t in txns if t.transaction_type == "DEPOSIT")
        self.assertEqual(deposit.net_amount, Decimal("10595.12"))
        # one Price row for the inserted holding's market price
        self.assertEqual(len(prices), 1)
        self.assertEqual(prices[0].price, Decimal("41.49"))
        self.assertEqual(prices[0].currency, "EUR")

    async def test_confirm_snapshot_sets_government_bond_flag_on_btp(self):
        import services.isp_portfolio_import as mod
        from shared.models import Account, Asset

        as_of = datetime(2026, 11, 26, tzinfo=timezone.utc)
        account = Account(id="acct-1", user_id="u1", name="ISP", account_type="BROKERAGE")
        holdings = [
            mod.IspPreviewHolding(import_hash="h-btp", isin="IT0005622128", description="BTP TF 2,70% 15OT27",
                                  asset_class="BOND", quantity=Decimal("10000"), price_per_unit=Decimal("1.01039081"),
                                  market_price_per_unit=Decimal("0.9955"), market_value=Decimal("9955.00"),
                                  fx_rate_to_eur=Decimal("1.0"), price_per_unit_eur=Decimal("1.010391"),
                                  market_value_eur=Decimal("9955.00")),
            mod.IspPreviewHolding(import_hash="h-etf", isin="IE00B1YZSC51", description="ISHARES CORE MSCI EU",
                                  asset_class="ETF", quantity=Decimal("295"), price_per_unit=Decimal("39.274983"),
                                  market_price_per_unit=Decimal("41.49"), market_value=Decimal("12239.55"),
                                  fx_rate_to_eur=Decimal("1.0"), price_per_unit_eur=Decimal("39.274983"),
                                  market_value_eur=Decimal("12239.55")),
        ]
        preview = mod.IspPreview(holdings=holdings, cash_eur=Decimal("0"), cash_hash="cash-hash",
                                 fx_rate_to_eur=Decimal("1.0"),
                                 deposit_account=None, grand_total_eur=None, total_rows=2)
        # execute order: Account, existing hashes, [no delete], per holding: Asset lookup, Price check
        db = _FakeDb([[account], [], [], [], [], []])
        result = await mod.confirm_snapshot(db, "u1", "acct-1", preview, as_of, {"h-btp", "h-etf"})
        self.assertEqual(result["saved"], 2)
        assets = {o.isin: o for o in db.added if isinstance(o, Asset)}
        self.assertTrue(assets["IT0005622128"].is_government_bond)
        self.assertFalse(assets["IE00B1YZSC51"].is_government_bond)


class _FakeUpload:
    def __init__(self, content: bytes, filename: str):
        self._content = content
        self.filename = filename

    async def read(self):
        return self._content


class _EmptyDb:
    async def execute(self, _q):
        return _FakeResult([])


class RouterTests(unittest.IsolatedAsyncioTestCase):
    async def test_upload_rejects_non_intesa_file_with_422(self):
        from fastapi import HTTPException
        from routers import isp_import
        with self.assertRaises(HTTPException) as ctx:
            await isp_import.upload_patrimonio(
                file=_FakeUpload(b"a,b\n1,2\n", "trades.csv"),
                as_of="2026-11-26", account_id=None,
                current_user=None, db=_EmptyDb(),
            )
        self.assertEqual(ctx.exception.status_code, 422)

    async def test_upload_returns_preview_for_sample(self):
        from unittest.mock import AsyncMock, patch
        from routers import isp_import
        fake_user = type("U", (), {"id": "u1"})()
        with (
            patch("services.isp_portfolio_import.FXService", lambda: _FakeFX()),
            patch("routers.isp_import.get_owned_account", AsyncMock()),
        ):
            resp = await isp_import.upload_patrimonio(
                file=_FakeUpload(SAMPLE.read_bytes(), "patrimonio.xlsx"),
                as_of="2026-11-26", account_id="acct-1",
                current_user=fake_user, db=_EmptyDb(),
            )
        self.assertEqual(len(resp.holdings), 8)
        self.assertEqual(resp.cash_eur, 10595.12)
        self.assertEqual(resp.fx_rate_to_eur, 1.0)
        self.assertIn("Deposito Amministrato", resp.deposit_account)

    async def test_confirm_unknown_account_404(self):
        from fastapi import HTTPException
        from routers import isp_import
        req = isp_import.IspConfirmRequest(
            account_id="missing", as_of="2026-11-26", import_hashes=[], cash_hash="c",
            cash_eur=0, fx_rate_to_eur=None, holdings=[],
        )
        fake_user = type("U", (), {"id": "u1"})()
        with self.assertRaises(HTTPException) as ctx:
            await isp_import.confirm_patrimonio(body=req, current_user=fake_user, db=_EmptyDb())
        self.assertEqual(ctx.exception.status_code, 404)

    async def test_confirm_returns_saved_counts(self):
        # Regression: the endpoint used to return None -> ResponseValidationError 500
        from unittest.mock import patch
        from routers import isp_import
        from shared.models import Account

        class _FakeHttp:
            async def aclose(self):
                pass

        class _FakeMD:
            _http = _FakeHttp()

            async def resolve_isin_to_ticker(self, isin):
                return None

        account = Account(id="acct-1", user_id="u1", name="ISP", account_type="BROKERAGE")
        holding = isp_import.IspHoldingResponse(
            import_hash="h-enel", isin="IT0003128367", description="ENEL", asset_class="EQUITY",
            quantity=1000.0, price_per_unit=6.245266, market_price_per_unit=9.362,
            market_value=9362.0, currency="EUR", fx_rate_to_eur=1.0,
            price_per_unit_eur=6.245266, market_value_eur=9362.0,
        )
        req = isp_import.IspConfirmRequest(
            account_id="acct-1", as_of="2026-11-26", import_hashes=["h-enel"], cash_hash="c",
            cash_eur=0, fx_rate_to_eur=1.0, holdings=[holding],
        )
        fake_user = type("U", (), {"id": "u1"})()
        # execute() order: Account, existing hashes, Asset lookup, Price check
        db = _FakeDb([[account], [], [], []])
        with patch("services.market_data_service.MarketDataService", lambda: _FakeMD()):
            resp = await isp_import.confirm_patrimonio(body=req, current_user=fake_user, db=db)
        self.assertIsInstance(resp, isp_import.IspConfirmResponse)
        self.assertEqual(resp.saved, 1)
        self.assertEqual(resp.skipped_duplicates, 0)
        self.assertEqual(resp.deleted_stale, 0)


    async def _upload_then_confirm(self, asset, drop_mark=False):
        """The browser's round trip for one ENEL row under an unknown section."""
        from unittest.mock import AsyncMock, patch
        from routers import isp_import
        from shared.models import Account, Transaction

        market_data = AsyncMock()
        market_data.resolve_isin_to_ticker.return_value = None
        user = type("U", (), {"id": "u1"})()
        content = _make_patrimonio_bytes(UnrecognizedSectionTests.ROWS[:2] + [["Totale Fondi"]])
        with patch("services.isp_portfolio_import.FXService", lambda: _FakeFX()):
            preview = await isp_import.upload_patrimonio(
                file=_FakeUpload(content, "patrimonio.xlsx"), as_of="2026-11-26", account_id=None,
                current_user=user, db=_EmptyDb())
        holding = preview.model_dump(mode="json")["holdings"][0]
        self.assertEqual((holding["asset_class"], holding["class_is_guess"]), ("EQUITY", True))
        if drop_mark:
            del holding["class_is_guess"]
        body = isp_import.IspConfirmRequest.model_validate({
            "account_id": "acct-1", "as_of": "2026-11-26", "import_hashes": [holding["import_hash"]],
            "cash_hash": "c", "cash_eur": 0, "fx_rate_to_eur": 1.0, "holdings": [holding],
        })
        account = Account(id="acct-1", user_id="u1", name="ISP", account_type="BROKERAGE")
        db = _FakeDb([[account], [], [asset], []])
        with patch("services.market_data_service.MarketDataService", lambda: market_data):
            resp = await isp_import.confirm_patrimonio(body=body, current_user=user, db=db)
        self.assertEqual(resp.saved, 1)
        return next(o for o in db.added if isinstance(o, Transaction)).raw_data

    async def test_guess_mark_survives_the_preview_and_protects_the_asset(self):
        from shared.models import Asset
        known = Asset(id="a1", symbol="IT0003128367", isin="IT0003128367", name="ENEL",
                      asset_class="ETF", exchange="ETFPLUS", currency="EUR")
        raw = await self._upload_then_confirm(known)
        self.assertEqual((known.asset_class, known.exchange), ("ETF", "ETFPLUS"))
        self.assertEqual((raw["asset_class"], raw["class_is_guess"]), ("EQUITY", True))

    async def test_confirm_without_the_guess_mark_is_reliable(self):
        from shared.models import Asset
        known = Asset(id="a1", symbol="IT0003128367", isin="IT0003128367", name="ENEL",
                      asset_class="ETF", exchange="ETFPLUS", currency="EUR")
        raw = await self._upload_then_confirm(known, drop_mark=True)
        self.assertEqual((known.asset_class, known.exchange), ("EQUITY", "MTA"))
        self.assertFalse(raw["class_is_guess"])

    async def test_confirm_resolves_etf_ticker(self):
        import services.isp_portfolio_import as mod
        from shared.models import Account, Asset

        class _FakeMD:
            async def resolve_isin_to_ticker(self, isin):
                return {"IE00B1YZSC51": "IWMO.DE"}.get(isin)

        as_of = datetime(2026, 11, 26, tzinfo=timezone.utc)
        account = Account(id="acct-1", user_id="u1", name="ISP", account_type="BROKERAGE")
        holding = mod.IspPreviewHolding(
            import_hash="h-etf", isin="IE00B1YZSC51", description="ISHARES CORE MSCI EU",
            asset_class="ETF", quantity=Decimal("295"), price_per_unit=Decimal("39.274983"),
            market_price_per_unit=Decimal("41.49"), market_value=Decimal("12239.55"),
            fx_rate_to_eur=Decimal("1.0"),
        )
        preview = mod.IspPreview(holdings=[holding], cash_eur=Decimal("0"), cash_hash="c",
                                 fx_rate_to_eur=Decimal("1.0"),
                                 deposit_account=None, grand_total_eur=None, total_rows=1)
        db = _FakeDb([[account], [], [], []])
        await mod.confirm_snapshot(db, "u1", "acct-1", preview, as_of, {"h-etf"}, market_data=_FakeMD())
        assets = [o for o in db.added if isinstance(o, Asset)]
        self.assertEqual(len(assets), 1)
        self.assertEqual(assets[0].polygon_ticker, "IWMO.DE")
        self.assertEqual(assets[0].isin, "IE00B1YZSC51")
        self.assertEqual(assets[0].symbol, "IE00B1YZSC51")
        self.assertEqual(assets[0].asset_class, "ETF")
        self.assertEqual(assets[0].exchange, "ETFPLUS")

    async def test_confirm_equity_gets_mta_exchange_and_ticker(self):
        import services.isp_portfolio_import as mod
        from shared.models import Account, Asset

        class _FakeMD:
            async def resolve_isin_to_ticker(self, isin):
                return {"IT0003128367": "ENEL.MI"}.get(isin)

        as_of = datetime(2026, 11, 26, tzinfo=timezone.utc)
        account = Account(id="acct-1", user_id="u1", name="ISP", account_type="BROKERAGE")
        holding = mod.IspPreviewHolding(
            import_hash="h-enel", isin="IT0003128367", description="ENEL",
            asset_class="EQUITY", quantity=Decimal("1000"), price_per_unit=Decimal("6.245266"),
            market_price_per_unit=Decimal("9.362"), market_value=Decimal("9362.00"),
            fx_rate_to_eur=Decimal("1.0"),
        )
        preview = mod.IspPreview(holdings=[holding], cash_eur=Decimal("0"), cash_hash="c",
                                 fx_rate_to_eur=Decimal("1.0"),
                                 deposit_account=None, grand_total_eur=None, total_rows=1)
        db = _FakeDb([[account], [], [], []])
        await mod.confirm_snapshot(db, "u1", "acct-1", preview, as_of, {"h-enel"}, market_data=_FakeMD())
        assets = [o for o in db.added if isinstance(o, Asset)]
        self.assertEqual(len(assets), 1)
        self.assertEqual(assets[0].asset_class, "EQUITY")
        self.assertEqual(assets[0].exchange, "MTA")
        self.assertEqual(assets[0].polygon_ticker, "ENEL.MI")

    async def test_confirm_reimport_corrects_stale_asset_class(self):
        # ENEL was imported before the classification fix and sits as ETF/ETFPLUS;
        # re-importing the snapshot must update the existing Asset row to EQUITY/MTA.
        import services.isp_portfolio_import as mod
        from shared.models import Account, Asset

        as_of = datetime(2026, 11, 26, tzinfo=timezone.utc)
        account = Account(id="acct-1", user_id="u1", name="ISP", account_type="BROKERAGE")
        stale = Asset(id="a-enel", symbol="IT0003128367", isin="IT0003128367", name="ENEL",
                      asset_class="ETF", exchange="ETFPLUS", currency="EUR")
        holding = mod.IspPreviewHolding(
            import_hash="h-enel", isin="IT0003128367", description="ENEL",
            asset_class="EQUITY", quantity=Decimal("1000"), price_per_unit=Decimal("6.245266"),
            market_price_per_unit=Decimal("9.362"), market_value=Decimal("9362.00"),
            fx_rate_to_eur=Decimal("1.0"),
        )
        preview = mod.IspPreview(holdings=[holding], cash_eur=Decimal("0"), cash_hash="c",
                                 fx_rate_to_eur=Decimal("1.0"),
                                 deposit_account=None, grand_total_eur=None, total_rows=1)
        # execute() order: Account, existing hashes, Asset lookup (returns stale), Price check
        db = _FakeDb([[account], [], [stale], []])
        await mod.confirm_snapshot(db, "u1", "acct-1", preview, as_of, {"h-enel"})
        self.assertIs(stale.asset_class, "EQUITY")
        self.assertEqual(stale.exchange, "MTA")
        # no new Asset row created — the existing one was corrected in place
        self.assertEqual([o for o in db.added if isinstance(o, Asset)], [])


class PlanConfirmTests(unittest.TestCase):
    def _holding(self, h):
        return IspPreviewHolding(
            import_hash=h, isin="IT0000000001", description="x", asset_class="BOND",
            quantity=Decimal("1"), price_per_unit=Decimal("1"), market_price_per_unit=Decimal("1"),
            market_value=Decimal("1"),
        )

    def test_insert_skip_and_delete(self):
        existing = {"old-1", "same-1"}
        holdings = [self._holding("same-1"), self._holding("new-1"), self._holding("unapproved")]
        plan = plan_confirm(existing, holdings, "cash-hash", {"same-1", "new-1", "cash-hash"})
        self.assertEqual([h.import_hash for h in plan.insert], ["new-1"])
        self.assertEqual(plan.skip_duplicates, ["same-1"])
        self.assertEqual(plan.delete_stale_hashes, ["old-1"])
        self.assertTrue(plan.insert_cash)

    def test_double_confirm_skips_everything(self):
        holdings = [self._holding("h1")]
        first = plan_confirm(set(), holdings, "cash", {"h1", "cash"})
        self.assertEqual(len(first.insert), 1)
        second = plan_confirm({"h1", "cash"}, holdings, "cash", {"h1", "cash"})
        self.assertEqual(second.insert, [])
        self.assertEqual(second.skip_duplicates, ["h1"])
        self.assertFalse(second.insert_cash)
        self.assertEqual(second.delete_stale_hashes, [])


if __name__ == "__main__":
    unittest.main()
