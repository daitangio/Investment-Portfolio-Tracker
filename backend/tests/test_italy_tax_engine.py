import sys
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from shared.assets import is_government_bond_name
from shared.models import Asset, Transaction
from services.italy_tax_engine import (
    CARRYFORWARD_YEARS,
    GOV_RATE,
    STD_RATE,
    ItalyTaxEngine,
    summary_to_csv,
)

UTC = timezone.utc


class GovBondNameTests(unittest.TestCase):
    def test_government_bonds_match(self):
        for desc in ["BTP 15OT27 2,70%", "BTP ITALIA 23GN31 1,60CUM", "BTP VALORE 10MZ32",
                     "BTPVAL 27OT31 STEPUP", "BOT 14MY28", "CCTeu 15AP30", "CTZ 24MR26"]:
            self.assertTrue(is_government_bond_name(desc), desc)

    def test_non_government_do_not_match(self):
        for desc in ["ENEL SPA", "ENI 3,50% 2030", "ISHARES CORE MSCI EU", "BTPXYZ CORP", "", None]:
            self.assertFalse(is_government_bond_name(desc), desc)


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
    """Queued execute() responses, popped in call order."""

    def __init__(self, responses):
        self._responses = list(responses)

    async def execute(self, q):
        return _FakeResult(self._responses.pop(0) if self._responses else [])


def _asset(aid, symbol, name, asset_class, gov=False, isin=None):
    return Asset(id=aid, symbol=symbol, name=name, asset_class=asset_class,
                 currency="EUR", isin=isin or symbol, is_government_bond=gov)


def _txn(tid, ttype, at, asset_id=None, qty=None, price=None, net=None, fees="0",
         withheld=None, status="SETTLED"):
    return Transaction(
        id=tid, account_id="acct-1", user_id="u1", asset_id=asset_id,
        transaction_type=ttype, status=status, quantity=qty, price_per_unit=price,
        fees=Decimal(fees), net_amount=net, currency="EUR",
        fx_rate_to_eur=Decimal("1.0"),
        net_amount_eur=net, tax_withheld=withheld,
        transacted_at=at,
    )


BTP = _asset("a-btp", "IT0005622128", "BTP TF 2,70% 15OT27", "BOND", gov=True)
ETF = _asset("a-etf", "IE00B1YZSC51", "ISHARES CORE MSCI EU", "ETF", gov=False)
CORP = _asset("a-corp", "XS1234567890", "ENI 3,50% 2030", "BOND", gov=False)


def _buy(tid, asset, at, qty, price):
    return _txn(tid, "BUY", at, asset.id, qty=Decimal(str(qty)), price=Decimal(str(price)),
                net=Decimal(str(qty)) * Decimal(str(price)))


def _sell(tid, asset, at, qty, price):
    return _txn(tid, "SELL", at, asset.id, qty=Decimal(str(qty)), price=Decimal(str(price)),
                net=Decimal(str(qty)) * Decimal(str(price)))


class GainsTests(unittest.IsolatedAsyncioTestCase):
    async def test_btp_gain_at_125_etf_gain_at_26(self):
        rows = [
            (_buy("b1", BTP, datetime(2026, 3, 1, tzinfo=UTC), 10000, "1.00"), BTP),
            (_sell("s1", BTP, datetime(2026, 6, 1, tzinfo=UTC), 10000, "1.05"), BTP),
            (_buy("b2", ETF, datetime(2026, 4, 1, tzinfo=UTC), 10, "100"), ETF),
            (_sell("s2", ETF, datetime(2026, 7, 1, tzinfo=UTC), 10, "120"), ETF),
        ]
        db = _FakeDb([rows])
        engine = ItalyTaxEngine(db, fx=None)
        gains = await engine.gains_for_year("u1", 2026)
        self.assertEqual(len(gains), 2)
        btp = next(g for g in gains if g.asset_id == BTP.id)
        etf = next(g for g in gains if g.asset_id == ETF.id)
        self.assertEqual(btp.gain_eur, Decimal("500.00"))
        self.assertEqual(btp.aliquota, GOV_RATE)
        self.assertEqual(btp.imposta, Decimal("62.50"))
        self.assertTrue(btp.is_government_bond)
        self.assertEqual(etf.gain_eur, Decimal("200.00"))
        self.assertEqual(etf.aliquota, STD_RATE)
        self.assertEqual(etf.imposta, Decimal("52.00"))
        self.assertFalse(etf.is_government_bond)

    async def test_corporate_bond_at_26(self):
        rows = [
            (_buy("b1", CORP, datetime(2026, 1, 10, tzinfo=UTC), 5000, "1.00"), CORP),
            (_sell("s1", CORP, datetime(2026, 9, 10, tzinfo=UTC), 5000, "1.02"), CORP),
        ]
        db = _FakeDb([rows])
        gains = await ItalyTaxEngine(db, fx=None).gains_for_year("u1", 2026)
        self.assertEqual(gains[0].aliquota, STD_RATE)
        self.assertEqual(gains[0].imposta, Decimal("26.00"))  # 100 * 0.26

    async def test_cross_year_exclusion(self):
        rows = [
            (_buy("b1", BTP, datetime(2025, 3, 1, tzinfo=UTC), 10000, "1.00"), BTP),
            (_sell("s1", BTP, datetime(2025, 6, 1, tzinfo=UTC), 10000, "1.05"), BTP),
        ]
        db = _FakeDb([rows, rows])  # gains 2026 + losses window replay
        engine = ItalyTaxEngine(db, fx=None)
        self.assertEqual(await engine.gains_for_year("u1", 2026), [])
        gains_2025 = await engine.gains_for_year("u1", 2025)
        self.assertEqual(len(gains_2025), 1)


class LossesTests(unittest.IsolatedAsyncioTestCase):
    def _engine_with(self, rows_by_year):
        # losses_for_year replays once over [year-4, year]; rows include all years
        all_rows = [r for rows in rows_by_year for r in rows]
        db = _FakeDb([all_rows])
        return ItalyTaxEngine(db, fx=None)

    async def test_carryforward_offsets_gain(self):
        rows_2023 = [
            (_buy("b", BTP, datetime(2023, 1, 1, tzinfo=UTC), 10000, "1.00"), BTP),
            (_sell("s", BTP, datetime(2023, 6, 1, tzinfo=UTC), 10000, "0.97"), BTP),  # -300
        ]
        rows_2026 = [
            (_buy("b2", ETF, datetime(2026, 1, 1, tzinfo=UTC), 10, "100"), ETF),
            (_sell("s2", ETF, datetime(2026, 6, 1, tzinfo=UTC), 10, "200"), ETF),  # +1000
        ]
        engine = self._engine_with([rows_2023, rows_2026])
        rep = await engine.losses_for_year("u1", 2026)
        self.assertEqual(rep.losses_used, Decimal("300.00"))
        self.assertEqual(rep.net_gain_year, Decimal("1000.00"))
        self.assertEqual(rep.carryforward, [])  # fully used

    async def test_loss_older_than_4_years_expires(self):
        rows_2021 = [
            (_buy("b", BTP, datetime(2021, 1, 1, tzinfo=UTC), 10000, "1.00"), BTP),
            (_sell("s", BTP, datetime(2021, 6, 1, tzinfo=UTC), 10000, "0.97"), BTP),  # -300
        ]
        rows_2026 = [
            (_buy("b2", ETF, datetime(2026, 1, 1, tzinfo=UTC), 10, "100"), ETF),
            (_sell("s2", ETF, datetime(2026, 6, 1, tzinfo=UTC), 10, "200"), ETF),  # +1000
        ]
        engine = self._engine_with([rows_2021, rows_2026])
        rep = await engine.losses_for_year("u1", 2026)
        self.assertEqual(rep.losses_used, Decimal("0.00"))  # 2021 outside window 2022..2025
        self.assertEqual(rep.carryforward, [])

    async def test_residual_carryforward_keeps_origin_year(self):
        rows_2024 = [
            (_buy("b", BTP, datetime(2024, 1, 1, tzinfo=UTC), 10000, "1.00"), BTP),
            (_sell("s", BTP, datetime(2024, 6, 1, tzinfo=UTC), 10000, "0.95"), BTP),  # -500
        ]
        rows_2026 = [
            (_buy("b2", ETF, datetime(2026, 1, 1, tzinfo=UTC), 10, "100"), ETF),
            (_sell("s2", ETF, datetime(2026, 6, 1, tzinfo=UTC), 10, "130"), ETF),  # +300
        ]
        engine = self._engine_with([rows_2024, rows_2026])
        rep = await engine.losses_for_year("u1", 2026)
        self.assertEqual(rep.losses_used, Decimal("300.00"))
        self.assertEqual(len(rep.carryforward), 1)
        self.assertEqual(rep.carryforward[0].year, 2024)
        self.assertEqual(rep.carryforward[0].amount_eur, Decimal("200.00"))

    def test_window_is_four_years(self):
        self.assertEqual(CARRYFORWARD_YEARS, 4)


class IncomeTests(unittest.IsolatedAsyncioTestCase):
    async def test_dividends_at_26_with_withheld(self):
        div = _txn("d1", "DIVIDEND", datetime(2026, 5, 15, tzinfo=UTC),
                   ETF.id, net=Decimal("100"), withheld=Decimal("26"))
        db = _FakeDb([[(div, ETF)]])
        rows = await ItalyTaxEngine(db, fx=None).dividends_for_year("u1", 2026)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].gross_eur, Decimal("100.00"))
        self.assertEqual(rows[0].tax_withheld_eur, Decimal("26.00"))
        self.assertEqual(rows[0].aliquota, STD_RATE)
        self.assertEqual(rows[0].imposta, Decimal("26.00"))

    async def test_interest_gov_at_125_corp_at_26(self):
        i_gov = _txn("i1", "INTEREST", datetime(2026, 6, 1, tzinfo=UTC), BTP.id, net=Decimal("120"))
        i_corp = _txn("i2", "INTEREST", datetime(2026, 6, 2, tzinfo=UTC), CORP.id, net=Decimal("80"))
        db = _FakeDb([[(i_gov, BTP), (i_corp, CORP)]])
        rows = await ItalyTaxEngine(db, fx=None).interest_for_year("u1", 2026)
        by_asset = {r.asset_id: r for r in rows}
        self.assertEqual(by_asset[BTP.id].aliquota, GOV_RATE)
        self.assertEqual(by_asset[BTP.id].imposta, Decimal("15.00"))
        self.assertEqual(by_asset[CORP.id].aliquota, STD_RATE)
        self.assertEqual(by_asset[CORP.id].imposta, Decimal("20.80"))

    async def test_empty_year_returns_empty_lists(self):
        db = _FakeDb([[], [], []])
        engine = ItalyTaxEngine(db, fx=None)
        self.assertEqual(await engine.dividends_for_year("u1", 2025), [])
        self.assertEqual(await engine.interest_for_year("u1", 2025), [])
        self.assertEqual(await engine.tax_withheld_for_year("u1", 2025), Decimal("0.00"))


class SummaryTests(unittest.IsolatedAsyncioTestCase):
    async def test_summary_aggregates_buckets_and_withheld(self):
        replay_rows = [
            (_buy("b1", BTP, datetime(2026, 3, 1, tzinfo=UTC), 10000, "1.00"), BTP),
            (_sell("s1", BTP, datetime(2026, 6, 1, tzinfo=UTC), 10000, "1.05"), BTP),   # +500 gov
            (_buy("b2", ETF, datetime(2026, 4, 1, tzinfo=UTC), 10, "100"), ETF),
            (_sell("s2", ETF, datetime(2026, 7, 1, tzinfo=UTC), 10, "120"), ETF),       # +200 other
        ]
        div = _txn("d1", "DIVIDEND", datetime(2026, 5, 15, tzinfo=UTC), ETF.id,
                   net=Decimal("100"), withheld=Decimal("26"))
        interest = _txn("i1", "INTEREST", datetime(2026, 6, 1, tzinfo=UTC), BTP.id, net=Decimal("120"))
        # execute order: gains replay, losses replay, dividends, interest, withheld
        db = _FakeDb([
            replay_rows,            # gains_for_year replay
            replay_rows,            # losses_for_year replay (same year window covers 2026 only)
            [(div, ETF)],           # dividends
            [(interest, BTP)],      # interest
            [("EUR", Decimal("26"), Decimal("1.0"))],  # withheld
        ])
        s = await ItalyTaxEngine(db, fx=None).summary_for_year("u1", 2026)
        self.assertEqual(s.year, 2026)
        self.assertEqual(s.total_gain, Decimal("700.00"))
        self.assertEqual(s.gain_gov_125, Decimal("500.00"))
        self.assertEqual(s.gain_other_26, Decimal("200.00"))
        # 500*0.125 + 200*0.26 + 100*0.26 + 120*0.125
        self.assertEqual(s.tax_due, Decimal("62.50") + Decimal("52.00") + Decimal("26.00") + Decimal("15.00"))
        self.assertEqual(s.dividends, Decimal("100.00"))
        self.assertEqual(s.dividends_tax, Decimal("26.00"))
        self.assertEqual(s.interest, Decimal("120.00"))
        self.assertEqual(s.interest_tax, Decimal("15.00"))
        self.assertEqual(s.tax_withheld, Decimal("26.00"))
        self.assertEqual(s.net_tax, s.tax_due - Decimal("26.00"))
        self.assertEqual(len(s.gains), 2)
        self.assertEqual(len(s.dividend_rows), 1)
        self.assertEqual(len(s.interest_rows), 1)

    async def test_csv_export_has_all_sections(self):
        replay_rows = [
            (_buy("b1", BTP, datetime(2026, 3, 1, tzinfo=UTC), 10000, "1.00"), BTP),
            (_sell("s1", BTP, datetime(2026, 6, 1, tzinfo=UTC), 10000, "1.05"), BTP),
        ]
        db = _FakeDb([replay_rows, replay_rows, [], [], []])
        s = await ItalyTaxEngine(db, fx=None).summary_for_year("u1", 2026)
        csv_text = summary_to_csv(s)
        for section in ("SUMMARY", "GAINS", "DIVIDENDS", "INTEREST", "LOSSES"):
            self.assertIn(section, csv_text)
        self.assertIn("IT0005622128", csv_text)
        self.assertIn("62.50", csv_text)


class RouterTests(unittest.IsolatedAsyncioTestCase):
    async def test_jurisdictions_include_italy(self):
        from routers import tax
        js = await tax.list_jurisdictions()
        self.assertIn({"code": "IT", "label": "Italy", "available": True},
                      [j.model_dump() for j in js])

    async def test_summary_endpoint_shape(self):
        from routers import tax
        replay_rows = [
            (_buy("b1", BTP, datetime(2026, 3, 1, tzinfo=UTC), 10000, "1.00"), BTP),
            (_sell("s1", BTP, datetime(2026, 6, 1, tzinfo=UTC), 10000, "1.05"), BTP),
        ]
        db = _FakeDb([replay_rows, replay_rows, [], [], []])
        user = SimpleNamespace(id="u1")
        orig = tax._engine
        tax._engine = lambda d: ItalyTaxEngine(d, fx=None)
        try:
            resp = await tax.it_summary(year=2026, current_user=user, db=db)
        finally:
            tax._engine = orig
        self.assertEqual(resp.year, 2026)
        self.assertAlmostEqual(resp.total_gain, 500.0)
        self.assertAlmostEqual(resp.gain_gov_125, 500.0)
        self.assertAlmostEqual(resp.tax_due, 62.5)

    async def test_gains_endpoint_rows(self):
        from routers import tax
        replay_rows = [
            (_buy("b1", BTP, datetime(2026, 3, 1, tzinfo=UTC), 10000, "1.00"), BTP),
            (_sell("s1", BTP, datetime(2026, 6, 1, tzinfo=UTC), 10000, "1.05"), BTP),
        ]
        db = _FakeDb([replay_rows])
        user = SimpleNamespace(id="u1")
        orig = tax._engine
        tax._engine = lambda d: ItalyTaxEngine(d, fx=None)
        try:
            rows = await tax.it_gains(year=2026, current_user=user, db=db)
        finally:
            tax._engine = orig
        self.assertEqual(len(rows), 1)
        self.assertAlmostEqual(rows[0].aliquota, 0.125)
        self.assertAlmostEqual(rows[0].imposta, 62.5)
