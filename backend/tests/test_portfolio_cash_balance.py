import asyncio
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from routers.portfolio import (
    _cash_balance_eur,
    _to_summary_response,
    get_portfolio_summary,
)
from services.portfolio_engine import PortfolioSummary

AS_OF = datetime(2026, 6, 30, 12, 0, tzinfo=timezone.utc)


class RecordingDB:
    """Fake AsyncSession that records queries and returns a fixed scalar."""

    def __init__(self, scalar):
        self._scalar = scalar
        self.queries = []

    async def execute(self, query):
        self.queries.append(query)
        return SimpleNamespace(scalar=lambda: self._scalar)


def make_summary() -> PortfolioSummary:
    return PortfolioSummary(
        total_market_value=Decimal("80000"),
        total_cost_basis=Decimal("70000"),
        total_unrealized_gain=Decimal("10000"),
        total_unrealized_gain_pct=Decimal("14.28"),
        total_realized_gain=Decimal("0"),
        total_income=Decimal("0"),
        total_pnl=Decimal("0"),
        total_pnl_pct=Decimal("0"),
        dividend_income=Decimal("0"),
        staking_income=Decimal("0"),
        holdings=[],
        as_of=AS_OF,
    )


class FakeEngine:
    def __init__(self, summary):
        self._summary = summary

    async def get_portfolio_summary(self, **_kwargs):
        return self._summary


class CashBalanceEurTests(unittest.TestCase):
    def test_returns_decimal_from_scalar(self):
        db = RecordingDB(Decimal("7500"))
        out = asyncio.run(_cash_balance_eur("u1", ["acc-1"], db, AS_OF))
        self.assertEqual(out, Decimal("7500"))
        self.assertIsInstance(out, Decimal)

    def test_none_scalar_becomes_zero(self):
        db = RecordingDB(None)
        out = asyncio.run(_cash_balance_eur("u1", ["acc-1"], db, AS_OF))
        self.assertEqual(out, Decimal("0"))

    def test_query_shape(self):
        db = RecordingDB(Decimal("0"))
        asyncio.run(_cash_balance_eur("u1", ["acc-1"], db, AS_OF))
        sql = str(db.queries[0].compile(compile_kwargs={"literal_binds": True})).lower()
        # signed CASE: deposits positive, withdrawals negative
        self.assertIn("case when", sql)
        self.assertIn("'deposit'", sql)
        self.assertIn("'withdrawal'", sql)
        # EUR base with fallback to net_amount * fx_rate_to_eur
        self.assertIn("net_amount_eur", sql)
        self.assertIn("fx_rate_to_eur", sql)
        # cash-only rows: no linked asset, settled, time-bounded, account scoped
        self.assertIn("asset_id is null", sql)
        self.assertIn("'settled'", sql)
        self.assertIn("transacted_at", sql)
        self.assertIn("account_id in (", sql)


class RemovedTaxFieldsAbsentTests(unittest.TestCase):
    def test_summary_response_has_no_stlt_split(self):
        from routers.portfolio import PortfolioSummaryResponse, PeriodMetrics
        for model in (PortfolioSummaryResponse, PeriodMetrics):
            for field in ("total_realized_gain_short", "total_realized_gain_long",
                          "period_realized_gain_short", "period_realized_gain_long",
                          "realized_gain_short", "realized_gain_long"):
                self.assertNotIn(field, model.model_fields)

    def test_account_and_transaction_responses_have_no_tax_metadata(self):
        from routers.portfolio import AccountCreate, AccountResponse
        from routers.transactions import TransactionResponse
        self.assertNotIn("is_taxable", AccountCreate.model_fields)
        self.assertNotIn("is_taxable", AccountResponse.model_fields)
        self.assertNotIn("franking_pct", TransactionResponse.model_fields)
        self.assertNotIn("franking_credit", TransactionResponse.model_fields)

    def test_engine_state_has_single_realized_accumulator(self):
        from services.portfolio_engine import PortfolioState, PortfolioSummary, RealizedFxEvent
        self.assertIn("realized_gain", PortfolioState.__dataclass_fields__)
        self.assertNotIn("realized_gain_short", PortfolioState.__dataclass_fields__)
        self.assertNotIn("realized_gain_long", PortfolioState.__dataclass_fields__)
        self.assertNotIn("kind", RealizedFxEvent.__dataclass_fields__)
        self.assertNotIn("total_realized_gain_short", PortfolioSummary.__dataclass_fields__)
        self.assertNotIn("total_realized_gain_long", PortfolioSummary.__dataclass_fields__)


class SummaryResponseCashTests(unittest.TestCase):
    def test_to_summary_response_maps_cash_balance(self):
        resp = _to_summary_response(make_summary(), None, Decimal("123.45"))
        self.assertEqual(resp.cash_balance, 123.45)

    def test_to_summary_response_defaults_to_zero(self):
        resp = _to_summary_response(make_summary())
        self.assertEqual(resp.cash_balance, 0.0)


class GetPortfolioSummaryCashTests(unittest.TestCase):
    def _run_endpoint(self, cash_eur: Decimal, eur_to_display: Decimal, currency: str):
        user = SimpleNamespace(id="u1", cost_basis_method="FIFO")
        with patch("routers.portfolio._get_engine", lambda db: FakeEngine(make_summary())), \
             patch("routers.portfolio._cash_balance_eur", new=AsyncMock(return_value=cash_eur)) as cash_mock, \
             patch("routers.portfolio._display_conversion_rate", new=AsyncMock(return_value=eur_to_display)):
            result = asyncio.run(get_portfolio_summary(
                account_ids=["acc-1"],
                as_of=None,
                period=None,
                start_date=None,
                end_date=None,
                currency=currency,
                include_holding_period_metrics=False,
                current_user=user,
                db=object(),
            ))
        return result, cash_mock

    def test_cash_converted_to_display_currency(self):
        result, cash_mock = self._run_endpoint(Decimal("7500"), Decimal("1.6"), "USD")
        self.assertEqual(result.cash_balance, 7500 * 1.6)
        # aggregation is scoped to the summary accounts and as_of
        _, kwargs = cash_mock.call_args
        args = cash_mock.call_args[0]
        self.assertEqual(args[0], "u1")
        self.assertEqual(args[1], ["acc-1"])
        self.assertEqual(args[3], AS_OF)

    def test_eur_display_needs_no_conversion(self):
        result, _ = self._run_endpoint(Decimal("7500"), Decimal("1"), "EUR")
        self.assertEqual(result.cash_balance, 7500.0)

    def test_negative_net_returned_unclamped(self):
        result, _ = self._run_endpoint(Decimal("-1000"), Decimal("1"), "EUR")
        self.assertEqual(result.cash_balance, -1000.0)


if __name__ == "__main__":
    unittest.main()
