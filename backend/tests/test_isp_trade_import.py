import sys
import unittest
from datetime import datetime
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from services.isp_portfolio_import import exchange_for_asset_class, scoped_hash
from services.isp_trade_import import (
    SOURCE,
    _legacy_import_hash,
    confirm_trades,
    extract_pdf_pages,
    looks_like_trade_confirmation,
    parse_pdf,
    parse_trade_block,
    preview_trades,
    split_trade_blocks,
)

SAMPLES = Path(__file__).resolve().parents[2] / "docs" / "intesa-sample" / "sample-transactions"
ETF_PDF = SAMPLES / "TFAMB00001_etf-redacted.pdf"
BTP_PDF = SAMPLES / "TFAMB00001_btp-redacted.pdf"
DOUBLE_PDF = SAMPLES / "TFAMB00001_double-redacted.pdf"


class PdfExtractionTests(unittest.TestCase):
    def test_extracts_pages(self):
        pages = extract_pdf_pages(ETF_PDF.read_bytes())
        self.assertEqual(len(pages), 1)
        self.assertIn("CONFERMA OPERAZIONI IN TITOLI", pages[0])

    def test_detects_trade_confirmation(self):
        pages = extract_pdf_pages(DOUBLE_PDF.read_bytes())
        self.assertTrue(looks_like_trade_confirmation(pages))
        self.assertFalse(looks_like_trade_confirmation(["hello world"]))

    def test_split_finds_all_ordine_blocks(self):
        pages = extract_pdf_pages(DOUBLE_PDF.read_bytes())
        blocks = split_trade_blocks(pages)
        self.assertEqual(len(blocks), 2)

    def test_rejects_non_pdf(self):
        with self.assertRaises(ValueError):
            extract_pdf_pages(b"not a pdf at all")


class ParseEtfBuyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.trades = parse_pdf(ETF_PDF.read_bytes())

    def test_one_trade(self):
        self.assertEqual(len(self.trades), 1)

    def test_fields(self):
        t = self.trades[0]
        self.assertEqual(t.ordine, "INTE1020026863576693")
        self.assertEqual(t.transaction_type, "BUY")
        self.assertEqual(t.isin, "IE00B1YZSC51")
        self.assertIn("ISHARES CORE MSCI EU", t.description)
        self.assertEqual(t.quantity, Decimal("25"))
        self.assertEqual(t.price_per_unit, Decimal("39.64"))
        self.assertEqual(t.asset_class, "ETF")
        self.assertEqual(t.currency, "EUR")
        self.assertEqual(t.executed_at, datetime(2026, 10, 20, 9, 45, 29))
        self.assertEqual(t.settled_at, datetime(2026, 10, 22))

    def test_fees_folded_and_net(self):
        t = self.trades[0]
        # COMMISSIONI 3.50 + SPESE 0.50 + COSTI 2.50 = 6.50
        self.assertEqual(t.fees, Decimal("6.50"))
        self.assertEqual(t.net_amount, Decimal("997.50"))
        # invariant: qty*price + fees == TOTALE
        self.assertEqual(t.quantity * t.price_per_unit + t.fees, t.net_amount)

    def test_import_hash_stable(self):
        again = parse_pdf(ETF_PDF.read_bytes())
        self.assertEqual(self.trades[0].import_hash, again[0].import_hash)
        self.assertNotEqual(self.trades[0].import_hash, parse_pdf(BTP_PDF.read_bytes())[0].import_hash)


class ParseBtpBuyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.trades = parse_pdf(BTP_PDF.read_bytes())

    def test_bond_detected_and_price_normalized(self):
        t = self.trades[0]
        self.assertEqual(t.asset_class, "BOND")
        self.assertEqual(t.isin, "IT0005735201")
        self.assertEqual(t.transaction_type, "BUY")
        self.assertEqual(t.quantity, Decimal("3000"))
        # PREZZO 100.000000 -> /100 -> 1.0
        self.assertEqual(t.price_per_unit, Decimal("1"))
        self.assertEqual(t.net_amount, Decimal("3000"))
        self.assertEqual(t.fees, Decimal("0"))


class ParseDoublePdfTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.trades = parse_pdf(DOUBLE_PDF.read_bytes())

    def test_two_trades(self):
        self.assertEqual(len(self.trades), 2)

    def test_first_is_etf_buy(self):
        t = self.trades[0]
        self.assertEqual(t.transaction_type, "BUY")
        self.assertEqual(t.isin, "IE00B1YZSC51")
        self.assertEqual(t.asset_class, "ETF")
        self.assertEqual(t.quantity, Decimal("75"))
        self.assertEqual(t.price_per_unit, Decimal("39.935"))
        self.assertEqual(t.fees, Decimal("10.19"))  # 7.19 + 0.50 + 2.50
        self.assertEqual(t.net_amount, Decimal("3005.32"))

    def test_second_is_btp_sell_with_folded_fees(self):
        t = self.trades[1]
        self.assertEqual(t.transaction_type, "SELL")
        self.assertEqual(t.isin, "IT0005495731")
        self.assertEqual(t.asset_class, "BOND")
        self.assertEqual(t.quantity, Decimal("5000"))
        # PREZZO 97.951000 -> /100 -> 0.97951
        self.assertEqual(t.price_per_unit, Decimal("0.97951"))
        # TOTALE 4.929,29
        self.assertEqual(t.net_amount, Decimal("4929.29"))
        # folded fee lines with printed signs: RATEO +52.02, IMPOSTA -6.50,
        # COMMISSIONI -10.28, SPESE -0.50, COSTI -3.00 => sum = 31.74
        # SELL: fees = -sum so that qty*price - fees == TOTALE
        self.assertEqual(t.fees, Decimal("-31.74"))
        # invariant: qty*price - fees == TOTALE
        self.assertAlmostEqual(
            float(t.quantity * t.price_per_unit - t.fees), float(t.net_amount), places=2
        )

    def test_distinct_hashes(self):
        h = [t.import_hash for t in self.trades]
        self.assertEqual(len(set(h)), 2)


class ParseVenueClassificationTests(unittest.TestCase):
    """The 'Sede di Esecuzione' venue decides the asset class: MOT -> BOND,
    ETFP -> ETF, MTA (azioni) -> EQUITY — an MTA stock is not an ETF."""

    BLOCK = (
        " INTE1234567890123 26/11/2026 ESEGUITO\n"
        "Codice e descrizione Titolo:\n"
        "780110 IT0003128367 ENEL\n"
        "Descrizione operazione :\n"
        "ACQUISTO ESECUZIONE DI ORDINI\n"
        "Eseguito per :\n"
        "1.000\n"
        "Data e ora di esecuzione :\n"
        "26/11/2026 11 18 01\n"
        "Sede di Esecuzione :\n"
        "{sede}\n"
        "Data di regolamento : 28/11/2026\n"
        "PREZZO  9,362000 EUR 9.362,00\n"
        "TOTALE  EUR 9.362,00\n"
    )

    def test_mta_sede_classified_as_equity(self):
        t = parse_trade_block(self.BLOCK.format(sede="IT MTA Azioni"))
        self.assertIsNotNone(t)
        self.assertEqual(t.isin, "IT0003128367")
        self.assertEqual(t.description, "ENEL")
        self.assertEqual(t.asset_class, "EQUITY")
        # per-unit price, not % of nominal
        self.assertEqual(t.price_per_unit, Decimal("9.362"))
        self.assertEqual(t.quantity, Decimal("1000"))
        self.assertEqual(t.net_amount, Decimal("9362.00"))

    def test_etfp_sede_classified_as_etf(self):
        block = self.BLOCK.format(sede="IT ETFP ETF").replace(
            "IT0003128367 ENEL", "IE00B1YZSC51 ISHARES CORE MSCI EU")
        t = parse_trade_block(block)
        self.assertEqual(t.asset_class, "ETF")
        self.assertEqual(t.price_per_unit, Decimal("9.362"))

    def test_mot_sede_still_classified_as_bond(self):
        block = self.BLOCK.format(sede="IT MOT TIT.STATO CLEAN").replace(
            "IT0003128367 ENEL", "IT0005735201 BTPVAL 27OT31 STEPUP")
        t = parse_trade_block(block)
        self.assertEqual(t.asset_class, "BOND")
        # bond price normalized from % of nominal
        self.assertEqual(t.price_per_unit, Decimal("0.09362"))

    def test_etfp_etc_trade_classified_as_etc(self):
        block = self.BLOCK.format(sede="IT ETFP ETF").replace(
            "IT0003128367 ENEL", "IE00B4NDSA12 INVESCO PHYSICAL GOLD")
        t = parse_trade_block(block)
        self.assertEqual(t.asset_class, "ETC")
        # per-unit price, not % of nominal
        self.assertEqual(t.price_per_unit, Decimal("9.362"))
        self.assertEqual(exchange_for_asset_class(t.asset_class), "ETFPLUS")

    def test_recognized_venues_are_not_guesses(self):
        for sede, expected in (
            ("IT EXM", "EQUITY"), ("EURONEXT MILAN", "EQUITY"), ("IT MTA Azioni", "EQUITY"),
            ("IT ETFP ETF", "ETF"), ("IT MOT TIT.STATO CLEAN", "BOND"),
            ("EURONEXT MILAN MOT", "BOND"), ("EURONEXT MILAN ETF", "ETF"),
        ):
            with self.subTest(sede=sede), self.assertNoLogs("services.isp_trade_import", "WARNING"):
                t = parse_trade_block(self.BLOCK.format(sede=sede))
                self.assertEqual((t.asset_class, t.class_is_guess), (expected, False))

    def test_venue_names_match_whole_words_only(self):
        for sede in ("EURONEXT PARIS", "EURONEXT", "XEXMX"):
            with self.subTest(sede=sede):
                self.assertTrue(parse_trade_block(self.BLOCK.format(sede=sede)).class_is_guess)

    def test_unrecognized_venue_with_italian_isin_is_guessed_equity(self):
        block = self.BLOCK.replace("IT0003128367 ENEL", "IT0003153415 SNAM SPA")
        missing = block.replace("Sede di Esecuzione :\n{sede}\n", "")
        for text, sede in ((block.format(sede="XX UNKNOWN"), "XX UNKNOWN"), (missing, None)):
            with self.subTest(sede=sede), self.assertLogs("services.isp_trade_import", "WARNING") as logs:
                t = parse_trade_block(text)
                self.assertEqual((t.asset_class, t.class_is_guess, t.sede), ("EQUITY", True, sede))
                self.assertEqual(t.price_per_unit, Decimal("9.362"))
                self.assertIn(repr(sede), logs.output[0])

    def test_unrecognized_venue_with_foreign_isin_is_guessed_etf_or_etc(self):
        for title, expected in (("IE00B1YZSC51 ISHARES CORE MSCI EU", "ETF"),
                                ("IE00B579F325 INVESCO PHYSICAL GOL", "ETC")):
            t = parse_trade_block(
                self.BLOCK.format(sede="XX UNKNOWN").replace("IT0003128367 ENEL", title))
            self.assertEqual((t.asset_class, t.class_is_guess), (expected, True))

    def test_unrecognized_venue_with_bond_name_is_a_bond(self):
        t = parse_trade_block(self.BLOCK.format(sede="XX UNKNOWN").replace(
            "IT0003128367 ENEL", "IT0005495731 BTP 15GN29 2.80%"))
        self.assertEqual((t.asset_class, t.class_is_guess), ("BOND", False))

    def test_unrecognized_venue_with_price_in_percent_is_a_bond(self):
        block = (
            self.BLOCK.format(sede="XX UNKNOWN")
            .replace("IT0003128367 ENEL", "XS1234567890 ACME 4% 2030")
            .replace("Eseguito per :\n1.000", "Eseguito per :\n5.000")
        )
        priced = block.replace("PREZZO  9,362000 EUR 9.362,00", "PREZZO  97,951000 EUR 4.897,55")
        t = parse_trade_block(priced)
        self.assertEqual((t.asset_class, t.class_is_guess), ("BOND", False))
        self.assertEqual(t.price_per_unit, Decimal("0.97951"))
        # without the printed total there is no evidence: the class is a guess
        t = parse_trade_block(block.replace("PREZZO  9,362000 EUR 9.362,00", "PREZZO  97,951000"))
        self.assertEqual((t.asset_class, t.class_is_guess), ("ETF", True))


class BulkOrderParsingTests(unittest.TestCase):
    """Bulk orders ('operazioni massive') confirm each partial execution in its
    own block under one ordine number; a block can also start on one page and
    continue (PREZZO/TOTALE section) on the next."""

    PAGE1 = (
        " CONFERMA OPERAZIONI IN TITOLI\n"
        " Ordine : del\n"
        " INTE1200000000000001 07/12/2026 ESEGUITO \n"
        " Codice e descrizione Titolo:\n"
        " 656780 IT0003128367 ENEL \n"
        " Descrizione operazione :\n"
        " VENDITA\n"
        " Eseguito per :\n"
        " 6,000\n"
        " Data e ora di esecuzione :\n"
        " 07/12/2026 10 10 48\n"
        " Sede di Esecuzione :\n"
        " IT CBOE DXE\n"
        " PREZZO  9,916000 EUR 59,50 \n"
        " COMMISSIONI BANCA 0,100000 EUR 0,06- \n"
        " COSTI INTERMEDIARIO  EUR 2,25- \n"
        " TOTALE  EUR 57,19 \n"
        " Data di regolamento : 09/12/2026\n"
        " Ordine : del\n"
        " INTE1200000000000001 07/12/2026 ESEGUITO \n"
        " Codice e descrizione Titolo:\n"
        " 656780 IT0003128367 ENEL \n"
        " Descrizione operazione :\n"
        " VENDITA\n"
        " Eseguito per :\n"
        " 12,000\n"
        " Data e ora di esecuzione :\n"
        " 07/12/2026 10 10 48\n"
        " Sede di Esecuzione :\n"
        " IT CBOE DXE\n"
    )
    PAGE2 = (
        " PREZZO  9,916000 EUR 118,99 \n"
        " COMMISSIONI BANCA 0,100000 EUR 0,12- \n"
        " TOTALE  EUR 118,87 \n"
        " Data di regolamento : 09/12/2026\n"
    )

    def trades(self):
        blocks = split_trade_blocks([self.PAGE1, self.PAGE2])
        return [t for t in (parse_trade_block(b) for b in blocks) if t]

    def test_page_join_yields_one_block_per_execution(self):
        self.assertEqual(len(split_trade_blocks([self.PAGE1, self.PAGE2])), 2)
        self.assertEqual(len(self.trades()), 2)

    def test_partial_executions_of_one_ordine_get_distinct_stable_hashes(self):
        first = self.trades()
        second = self.trades()
        self.assertEqual(first[0].ordine, first[1].ordine)
        self.assertNotEqual(first[0].import_hash, first[1].import_hash)
        self.assertEqual(
            [t.import_hash for t in first], [t.import_hash for t in second]
        )

    def test_page_spanning_block_keeps_totals(self):
        t2 = self.trades()[1]
        self.assertEqual(t2.quantity, Decimal("12"))
        self.assertEqual(t2.price_per_unit, Decimal("9.916"))
        self.assertEqual(t2.fees, Decimal("0.12"))
        self.assertEqual(t2.net_amount, Decimal("118.87"))
        self.assertEqual(t2.settled_at, datetime(2026, 12, 9))

    def test_costs_intermediario_folded_into_fees(self):
        t1 = self.trades()[0]
        # COMMISSIONI 0,06- + COSTI INTERMEDIARIO 2,25- = -2.31; SELL flips sign
        self.assertEqual(t1.fees, Decimal("2.31"))
        self.assertEqual(t1.net_amount, Decimal("57.19"))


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
    def __init__(self, responses):
        self._responses = list(responses)
        self.added = []
        self.committed = False

    async def execute(self, q):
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


class PreviewTests(unittest.IsolatedAsyncioTestCase):
    async def test_preview_enriches_eur(self):
        import services.isp_trade_import as mod
        orig = mod.FXService
        mod.FXService = lambda http=None: _FakeFX()
        try:
            preview = await mod.preview_trades(DOUBLE_PDF.read_bytes(), account_id="acct-1")
        finally:
            mod.FXService = orig
        self.assertEqual(preview.total_trades, 2)
        self.assertEqual(preview.duplicates, 0)
        for item in preview.trades:
            self.assertEqual(item.fx_rate_to_eur, Decimal("1.0"))
            self.assertIsNotNone(item.net_amount_eur)
            self.assertIsNotNone(item.price_per_unit_eur)

    async def test_preview_marks_duplicates(self):
        import services.isp_trade_import as mod
        orig = mod.FXService
        mod.FXService = lambda http=None: _FakeFX()
        try:
            first = await mod.preview_trades(ETF_PDF.read_bytes(), account_id="acct-1")
            existing = {t.import_hash for t in first.trades}
            second = await mod.preview_trades(ETF_PDF.read_bytes(), existing_hashes=existing, account_id="acct-1")
        finally:
            mod.FXService = orig
        self.assertEqual(second.duplicates, 1)
        self.assertTrue(all(t.duplicate for t in second.trades))

    async def test_preview_marks_legacy_ordine_only_hash_as_duplicate(self):
        import services.isp_trade_import as mod
        orig = mod.FXService
        mod.FXService = lambda http=None: _FakeFX()
        try:
            trades = parse_pdf(ETF_PDF.read_bytes())
            legacy = scoped_hash("acct-1", _legacy_import_hash(trades[0].ordine))
            preview = await mod.preview_trades(
                ETF_PDF.read_bytes(), existing_hashes={legacy}, account_id="acct-1"
            )
        finally:
            mod.FXService = orig
        self.assertEqual(preview.duplicates, 1)
        self.assertTrue(all(t.duplicate for t in preview.trades))


class ConfirmTests(unittest.IsolatedAsyncioTestCase):
    async def test_confirm_inserts_and_skips_duplicates(self):
        from shared.models import Account, Transaction

        import services.isp_trade_import as mod

        account = Account(id="acct-1", user_id="u1", name="ISP", account_type="BROKERAGE")
        trades = parse_pdf(ETF_PDF.read_bytes())

        from services.isp_trade_import import IspTradePreviewItem
        items = [
            IspTradePreviewItem(
                import_hash="h1", ordine=t.ordine, isin=t.isin, description=t.description,
                transaction_type=t.transaction_type, asset_class=t.asset_class,
                quantity=t.quantity, price_per_unit=t.price_per_unit, fees=t.fees,
                net_amount=t.net_amount, executed_at=t.executed_at, settled_at=t.settled_at,
                fx_rate_to_eur=Decimal("1.0"), net_amount_eur=Decimal("997.50"),
                price_per_unit_eur=Decimal("39.64"),
            )
            for t in trades
        ]

        # First confirm: account + existing hashes (empty) + asset lookup
        db = _FakeDb([[account], [], []])
        result = await mod.confirm_trades(db, "u1", "acct-1", items, {"h1"})
        self.assertEqual(result, {"saved": 1, "skipped_duplicates": 0})
        self.assertTrue(db.committed)
        txns = [o for o in db.added if isinstance(o, Transaction)]
        self.assertEqual(len(txns), 1)
        self.assertEqual(txns[0].transaction_type, "BUY")
        self.assertEqual(txns[0].source, "INTESA_TRADE")
        self.assertEqual(txns[0].institution, "intesa_sanpaolo")
        self.assertEqual(txns[0].import_hash, "h1")
        self.assertEqual(txns[0].currency, "EUR")

        # Second confirm with same hash: skip
        db2 = _FakeDb([[account], ["h1"], []])
        result2 = await mod.confirm_trades(db2, "u1", "acct-1", items, {"h1"})
        self.assertEqual(result2, {"saved": 0, "skipped_duplicates": 1})

    async def test_confirm_skips_intra_batch_duplicate_hash(self):
        """Two identical confirmation blocks in one PDF: the second must be
        skipped, not crash on the transactions_import_hash_key constraint."""
        from shared.models import Account

        import services.isp_trade_import as mod
        from services.isp_trade_import import IspTradePreviewItem

        account = Account(id="acct-1", user_id="u1", name="ISP", account_type="BROKERAGE")
        t = parse_pdf(ETF_PDF.read_bytes())[0]
        item = IspTradePreviewItem(
            import_hash="h-dup", ordine=t.ordine, isin=t.isin, description=t.description,
            transaction_type=t.transaction_type, asset_class=t.asset_class,
            quantity=t.quantity, price_per_unit=t.price_per_unit, fees=t.fees,
            net_amount=t.net_amount, executed_at=t.executed_at, settled_at=t.settled_at,
            fx_rate_to_eur=Decimal("1.0"), net_amount_eur=Decimal("997.50"),
            price_per_unit_eur=Decimal("39.64"),
        )
        db = _FakeDb([[account], [], []])
        result = await mod.confirm_trades(db, "u1", "acct-1", [item, item], {"h-dup"})
        self.assertEqual(result, {"saved": 1, "skipped_duplicates": 1})

    async def test_confirm_recognizes_legacy_ordine_only_hash(self):
        """A trade stored before executions got distinct hashes (ordine-only
        hash) must still be skipped when its PDF is re-imported."""
        from shared.models import Account

        import services.isp_trade_import as mod
        from services.isp_trade_import import IspTradePreviewItem

        account = Account(id="acct-1", user_id="u1", name="ISP", account_type="BROKERAGE")
        t = parse_pdf(ETF_PDF.read_bytes())[0]
        item = IspTradePreviewItem(
            import_hash="h-new", ordine=t.ordine, isin=t.isin, description=t.description,
            transaction_type=t.transaction_type, asset_class=t.asset_class,
            quantity=t.quantity, price_per_unit=t.price_per_unit, fees=t.fees,
            net_amount=t.net_amount, executed_at=t.executed_at, settled_at=t.settled_at,
            fx_rate_to_eur=Decimal("1.0"), net_amount_eur=Decimal("997.50"),
            price_per_unit_eur=Decimal("39.64"),
        )
        legacy = scoped_hash("acct-1", _legacy_import_hash(t.ordine))
        db = _FakeDb([[account], [legacy]])
        result = await mod.confirm_trades(db, "u1", "acct-1", [item], {"h-new"})
        self.assertEqual(result, {"saved": 0, "skipped_duplicates": 1})

    async def test_confirm_unknown_account_raises(self):
        import services.isp_trade_import as mod
        db = _FakeDb([[]])
        with self.assertRaises(LookupError):
            await mod.confirm_trades(db, "u1", "missing", [], set())

    async def test_confirm_equity_trade_gets_mta_exchange(self):
        from shared.models import Account, Asset

        import services.isp_trade_import as mod
        from services.isp_trade_import import IspTradePreviewItem

        account = Account(id="acct-1", user_id="u1", name="ISP", account_type="BROKERAGE")
        item = IspTradePreviewItem(
            import_hash="h-enel", ordine="INTE1", isin="IT0003128367", description="ENEL",
            transaction_type="BUY", asset_class="EQUITY",
            quantity=Decimal("1000"), price_per_unit=Decimal("9.362"), fees=Decimal("0"),
            net_amount=Decimal("9362.00"), executed_at=datetime(2026, 11, 26, 11, 18, 1),
            fx_rate_to_eur=Decimal("1.0"),
        )
        db = _FakeDb([[account], [], []])
        result = await mod.confirm_trades(db, "u1", "acct-1", [item], {"h-enel"})
        self.assertEqual(result, {"saved": 1, "skipped_duplicates": 0})
        assets = [o for o in db.added if isinstance(o, Asset)]
        self.assertEqual(len(assets), 1)
        self.assertEqual(assets[0].asset_class, "EQUITY")
        self.assertEqual(assets[0].exchange, "MTA")

    async def test_confirm_btp_trade_sets_government_bond_flag(self):
        from shared.models import Account, Asset

        import services.isp_trade_import as mod
        from services.isp_trade_import import IspTradePreviewItem

        account = Account(id="acct-1", user_id="u1", name="ISP", account_type="BROKERAGE")
        trades = parse_pdf(BTP_PDF.read_bytes())
        self.assertEqual(len(trades), 1)
        t = trades[0]
        self.assertEqual(t.asset_class, "BOND")
        item = IspTradePreviewItem(
            import_hash="h-btp", ordine=t.ordine, isin=t.isin, description=t.description,
            transaction_type=t.transaction_type, asset_class=t.asset_class,
            quantity=t.quantity, price_per_unit=t.price_per_unit, fees=t.fees,
            net_amount=t.net_amount, executed_at=t.executed_at, settled_at=t.settled_at,
            fx_rate_to_eur=Decimal("1.0"), net_amount_eur=t.net_amount,
            price_per_unit_eur=t.price_per_unit,
        )
        db = _FakeDb([[account], [], []])
        result = await mod.confirm_trades(db, "u1", "acct-1", [item], {"h-btp"})
        self.assertEqual(result, {"saved": 1, "skipped_duplicates": 0})
        assets = [o for o in db.added if isinstance(o, Asset)]
        self.assertEqual(len(assets), 1)
        self.assertEqual(assets[0].asset_class, "BOND")
        self.assertTrue(assets[0].is_government_bond)

    async def test_confirm_etf_trade_leaves_flag_false(self):
        from shared.models import Account, Asset

        import services.isp_trade_import as mod

        account = Account(id="acct-1", user_id="u1", name="ISP", account_type="BROKERAGE")
        trades = parse_pdf(ETF_PDF.read_bytes())
        from services.isp_trade_import import IspTradePreviewItem
        items = [
            IspTradePreviewItem(
                import_hash="h1", ordine=t.ordine, isin=t.isin, description=t.description,
                transaction_type=t.transaction_type, asset_class=t.asset_class,
                quantity=t.quantity, price_per_unit=t.price_per_unit, fees=t.fees,
                net_amount=t.net_amount, executed_at=t.executed_at, settled_at=t.settled_at,
                fx_rate_to_eur=Decimal("1.0"), net_amount_eur=Decimal("997.50"),
                price_per_unit_eur=Decimal("39.64"),
            )
            for t in trades
        ]
        db = _FakeDb([[account], [], []])
        await mod.confirm_trades(db, "u1", "acct-1", items, {"h1"})
        assets = [o for o in db.added if isinstance(o, Asset)]
        self.assertEqual(len(assets), 1)
        self.assertFalse(assets[0].is_government_bond)


class VenueRecordTests(unittest.IsolatedAsyncioTestCase):
    """From the printed page to the saved row: the venue, the class and the
    guess mark are recorded, and a guess never reclassifies a known asset."""

    async def _import(self, sede, asset=None, title="IT0003128367 ENEL"):
        from unittest.mock import patch
        import services.isp_trade_import as mod
        from shared.models import Account, Transaction

        page = "CONFERMA OPERAZIONI IN TITOLI\nOrdine :" + ParseVenueClassificationTests.BLOCK.format(
            sede=sede).replace("IT0003128367 ENEL", title)
        account = Account(id="acct-1", user_id="u1", name="ISP", account_type="BROKERAGE")
        with patch.object(mod, "extract_pdf_pages", lambda _content: [page]), \
             patch.object(mod, "FXService", lambda http=None: _FakeFX()):
            preview = await mod.preview_trades(b"", account_id="acct-1")
        db = _FakeDb([[account], [], [asset] if asset else []])
        result = await mod.confirm_trades(
            db, "u1", "acct-1", preview.trades, {t.import_hash for t in preview.trades})
        self.assertEqual(result["saved"], 1)
        return next(o for o in db.added if isinstance(o, Transaction)).raw_data

    async def test_recognized_venue_saved_with_the_trade(self):
        raw = await self._import("IT ETFP ETF", title="IE00B1YZSC51 ISHARES CORE MSCI EU")
        self.assertEqual((raw["sede"], raw["asset_class"], raw["class_is_guess"]), ("IT ETFP ETF", "ETF", False))

    async def test_unrecognized_venue_saved_and_logged(self):
        with self.assertLogs("services.isp_trade_import", "WARNING") as logs:
            raw = await self._import("XX UNKNOWN")
        self.assertEqual((raw["sede"], raw["asset_class"], raw["class_is_guess"]), ("XX UNKNOWN", "EQUITY", True))
        self.assertIn("XX UNKNOWN", logs.output[0])

    async def test_guess_keeps_the_class_of_a_known_etf(self):
        from shared.models import Asset
        dax = Asset(id="a-dax", symbol="LU0274211480", isin="LU0274211480", name="X DAX 1C",
                    asset_class="ETC", exchange="KNOWN", currency="EUR")
        await self._import("XX UNKNOWN", asset=dax, title="LU0274211480 X DAX 1C")
        self.assertEqual((dax.asset_class, dax.exchange), ("ETC", "KNOWN"))

    async def test_share_from_portfolio_stays_equity_after_trade_on_unknown_venue(self):
        """The original fault: ENEL imported as EQUITY by the portfolio file
        became an ETF at its next trade, because the venue was not recognized."""
        import services.isp_portfolio_import as portfolio
        from shared.models import Account, Asset
        from tests.test_isp_import import SectionClassificationTests, _make_patrimonio_bytes

        snapshot = portfolio.parse_patrimonio(_make_patrimonio_bytes(SectionClassificationTests.ROWS))
        enel = next(h for h in snapshot.holdings if h.isin == "IT0003128367")
        preview = portfolio.IspPreview(
            holdings=[portfolio.IspPreviewHolding(
                import_hash=enel.import_hash, isin=enel.isin, description=enel.description,
                asset_class=enel.asset_class, class_is_guess=enel.class_is_guess,
                quantity=enel.quantity, price_per_unit=enel.price_per_unit,
                market_price_per_unit=enel.market_price_per_unit, market_value=enel.market_value)],
            cash_eur=Decimal("0"), cash_hash="c", fx_rate_to_eur=Decimal("1"),
            deposit_account=None, grand_total_eur=None, total_rows=1)
        account = Account(id="acct-1", user_id="u1", name="ISP", account_type="BROKERAGE")
        db = _FakeDb([[account], [], [], []])
        await portfolio.confirm_snapshot(
            db, "u1", "acct-1", preview, datetime(2026, 12, 1), {enel.import_hash})
        asset = next(o for o in db.added if isinstance(o, Asset))
        self.assertEqual((asset.asset_class, asset.exchange), ("EQUITY", "MTA"))

        # a foreign-looking guess would differ from the known class, an Italian one would not:
        # force the class the old importer produced to prove that the mark protects the asset
        from unittest.mock import patch
        with patch("services.isp_trade_import.guess_asset_class", return_value="ETF"):
            raw = await self._import("IT CBOE DXE", asset=asset)
        self.assertEqual((raw["asset_class"], raw["class_is_guess"]), ("ETF", True))
        self.assertEqual((asset.asset_class, asset.exchange), ("EQUITY", "MTA"))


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
    """Tests for the PDF dispatch inside POST /api/v1/transactions/import."""

    async def test_import_rejects_non_intesa_pdf_with_422(self):
        from unittest.mock import patch, AsyncMock
        from fastapi import HTTPException
        from routers import transactions
        from shared.models import Account
        account = Account(id="acct-1", user_id="u1", name="ISP", account_type="BROKERAGE")
        fake_user = type("U", (), {"id": "u1"})()
        with patch("routers.transactions.cache_invalidate_user", AsyncMock()):
            with self.assertRaises(HTTPException) as ctx:
                await transactions.import_transactions(
                    file=_FakeUpload(b"not a pdf", "trades.pdf"),
                    account_id="acct-1", broker_hint="intesa_sanpaolo",
                    current_user=fake_user, db=_FakeDb([[account]]),
                )
        self.assertEqual(ctx.exception.status_code, 422)

    async def test_import_rejects_pdf_without_intesa_hint(self):
        from unittest.mock import patch, AsyncMock
        from fastapi import HTTPException
        from routers import transactions
        from shared.models import Account
        account = Account(id="acct-1", user_id="u1", name="ISP", account_type="BROKERAGE")
        fake_user = type("U", (), {"id": "u1"})()
        with patch("routers.transactions.cache_invalidate_user", AsyncMock()):
            with self.assertRaises(HTTPException) as ctx:
                await transactions.import_transactions(
                    file=_FakeUpload(DOUBLE_PDF.read_bytes(), "double.pdf"),
                    account_id="acct-1", broker_hint=None,
                    current_user=fake_user, db=_FakeDb([[account]]),
                )
        self.assertEqual(ctx.exception.status_code, 422)

    async def test_import_pdf_imports_all_trades(self):
        from unittest.mock import patch, AsyncMock
        import services.isp_trade_import as mod
        from routers import transactions
        from shared.models import Account

        orig = mod.FXService
        mod.FXService = lambda http=None: _FakeFX()
        account = Account(id="acct-1", user_id="u1", name="ISP", account_type="BROKERAGE")
        # execute() calls: account validation, existing hashes, confirm's account lookup, confirm's existing hashes, per-asset lookups
        db = _FakeDb([[account], [], [account], [], [], []])
        fake_user = type("U", (), {"id": "u1"})()
        try:
            with patch("routers.transactions.cache_invalidate_user", AsyncMock()):
                resp = await transactions.import_transactions(
                    file=_FakeUpload(DOUBLE_PDF.read_bytes(), "double.pdf"),
                    account_id="acct-1", broker_hint="intesa_sanpaolo",
                    current_user=fake_user, db=db,
                )
        finally:
            mod.FXService = orig
        self.assertEqual(resp.broker_detected, "Intesa Sanpaolo")
        self.assertEqual(resp.total_rows, 2)
        self.assertEqual(resp.imported, 2)
        self.assertEqual(resp.duplicates, 0)

    async def test_import_pdf_dedup_on_second_import(self):
        from unittest.mock import patch, AsyncMock
        import services.isp_trade_import as mod
        from routers import transactions
        from shared.models import Account, Transaction

        orig = mod.FXService
        mod.FXService = lambda http=None: _FakeFX()
        account = Account(id="acct-1", user_id="u1", name="ISP", account_type="BROKERAGE")
        fake_user = type("U", (), {"id": "u1"})()
        try:
            with patch("routers.transactions.cache_invalidate_user", AsyncMock()):
                # First import: account, existing hashes (empty), confirm account, confirm existing (empty), asset lookup
                db1 = _FakeDb([[account], [], [account], [], []])
                resp1 = await transactions.import_transactions(
                    file=_FakeUpload(ETF_PDF.read_bytes(), "etf.pdf"),
                    account_id="acct-1", broker_hint="intesa_sanpaolo",
                    current_user=fake_user, db=db1,
                )
                self.assertEqual(resp1.imported, 1)
                txns = [o for o in db1.added if isinstance(o, Transaction)]
                hashes = {t.import_hash for t in txns}
                # Second import: existing hashes now contain the first import's hash
                db2 = _FakeDb([[account], list(hashes), [account], list(hashes)])
                resp2 = await transactions.import_transactions(
                    file=_FakeUpload(ETF_PDF.read_bytes(), "etf.pdf"),
                    account_id="acct-1", broker_hint="intesa_sanpaolo",
                    current_user=fake_user, db=db2,
                )
        finally:
            mod.FXService = orig
        self.assertEqual(resp2.imported, 0)
        self.assertEqual(resp2.duplicates, 1)


if __name__ == "__main__":
    unittest.main()
