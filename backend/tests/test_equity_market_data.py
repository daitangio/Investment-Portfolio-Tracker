"""Italian shares priced on Borsa Italiana by ISIN: live price, history, the
stored daily close, and the pacing of the daily refresh (fake clock)."""
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from services.analytics_engine import AnalyticsEngine
from services.market_data_service import MarketDataService
from shared.models import Asset, Price

# Excerpt of https://www.borsaitaliana.it/borsa/azioni/scheda/IT0003128367-MTAA.html (2026-12-24)
SHARE_HTML = """
<div class="l-box u-pt u-pb">
<div class="summary-value">
<span class="t-text -black-warm-60 -formatPrice">
<strong>10.078</strong>
</span>
<span class="t-text -size-lg -cbalanced -percPrice">
<strong>+0.83%</strong>
</span>
</div>
</div>
<span class="t-text -block -size-xs | -xs">
Last Trade:
<strong>26/12/23&nbsp;&nbsp;5:37:24 PM</strong>
</span>
"""
SHARE_PAGE = "https://www.borsaitaliana.it/borsa/azioni/scheda/"
ETF_PAGE = "https://www.borsaitaliana.it/borsa/etf/scheda/"
TOKEN_PAGE = "https://grafici.borsaitaliana.it/summary-chart/"
CHART_API = "https://grafici.borsaitaliana.it/api/instruments/"
YAHOO = "https://query1.finance.yahoo.com/"
ENEL = "IT0003128367"
START = datetime(2026, 12, 1, tzinfo=timezone.utc)
END = datetime(2026, 12, 24, tzinfo=timezone.utc)


class Resp:
    def __init__(self, status_code, text="", payload=None, headers=None):
        self.status_code, self.text, self._payload = status_code, text, payload
        self.headers = headers or {}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self):
        return self._payload


class Http:
    """A route is one response, or a list served in order (the last one repeats)."""

    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    async def get(self, url, headers=None, params=None):
        self.calls.append(url)
        for prefix, resp in self.routes.items():
            if url.startswith(prefix):
                if isinstance(resp, list):
                    return resp.pop(0) if len(resp) > 1 else resp[0]
                return resp
        return Resp(404)

    async def aclose(self):
        pass


def chart(*closes):
    return Resp(200, payload={"history": {"historyDt": [
        {"dt": day, "openPx": c, "highPx": c, "lowPx": c, "closePx": c, "qty": 1} for day, c in closes]}})


def chart_routes(*closes):
    return {TOKEN_PAGE: Resp(200, '<chart-allinone token="t">'), CHART_API: chart(*closes)}


def service(routes):
    svc = MarketDataService()
    svc._http = Http(routes)
    return svc


def yahoo_spot(price):
    return Resp(200, payload={"chart": {"result": [{"meta": {"regularMarketPrice": price}}]}})


class ShareSpotTests(unittest.IsolatedAsyncioTestCase):
    async def test_price_is_per_unit_and_comes_from_the_share_page_only(self):
        svc = service({SHARE_PAGE: Resp(200, SHARE_HTML), YAHOO: yahoo_spot(1.0)})
        prices = await svc._get_batch_equity_prices([ENEL], {ENEL: "EUR"}, {ENEL: {"asset_class": "EQUITY"}})
        self.assertEqual(prices, {ENEL: 10.078})
        self.assertEqual(svc._http.calls, [f"{SHARE_PAGE}{ENEL}-MTAA.html?lang=en"])

    async def test_unusable_page_falls_back_without_waiting(self):
        pages = {
            "redirect": Resp(301), "refused": Resp(429, SHARE_HTML),
            "no price": Resp(200, SHARE_HTML.replace("10.078", "N.A.")),
            "zero": Resp(200, SHARE_HTML.replace("10.078", "0")),
        }
        for name, page in pages.items():
            with self.subTest(name), patch("services.market_data_service.asyncio.sleep", AsyncMock()) as sleep:
                svc = service({SHARE_PAGE: page, YAHOO: yahoo_spot(9.9)})
                self.assertEqual(await svc._get_equity_price(ENEL, "EUR", asset_class="EQUITY"), 9.9)
                self.assertEqual(sum(u.startswith(SHARE_PAGE) for u in svc._http.calls), 1)
                sleep.assert_not_awaited()

    async def test_other_instruments_never_request_the_share_page(self):
        for symbol, currency, cls in (
            ("AAPL", "USD", "EQUITY"), ("CBA", "AUD", "EQUITY"), (ENEL, "USD", "EQUITY"),
            ("NL0010273215", "EUR", "EQUITY"), ("IT0005622128", "EUR", "BOND"), ("IE00B1YZSC51", "EUR", "ETF"),
        ):
            with self.subTest(symbol=symbol, currency=currency):
                svc = service({SHARE_PAGE: Resp(200, SHARE_HTML), YAHOO: yahoo_spot(5.0)})
                await svc._get_equity_price(symbol, currency, asset_class=cls)
                self.assertFalse(any(u.startswith(SHARE_PAGE) for u in svc._http.calls))


class ShareHistoryTests(unittest.IsolatedAsyncioTestCase):
    CLOSES = (("20261222", 9.995), ("20261223", 10.078))

    async def _closes(self, cls, symbol=ENEL, currency="EUR"):
        rows = await service(chart_routes(*self.CLOSES))._get_equity_history(
            symbol, START, END, currency, asset_class=cls)
        return [r["close"] for r in rows]

    async def test_share_history_is_per_unit_and_bond_history_still_converted(self):
        self.assertEqual(await self._closes("EQUITY"), [9.995, 10.078])
        self.assertEqual((await self._closes("BOND", "IT0005622128"))[-1], 0.10078)

    async def test_empty_chart_falls_back_to_the_existing_providers(self):
        svc = service({TOKEN_PAGE: Resp(503)})
        svc._yahoo_history = AsyncMock(return_value=[{"date": "2026-12-23", "close": 10.0}])
        rows = await svc._get_equity_history(ENEL, START, END, "EUR", asset_class="EQUITY")
        self.assertEqual(rows, [{"date": "2026-12-23", "close": 10.0}])

    async def test_history_cached_for_another_class_is_not_reused(self):
        store = {}

        async def cache_set(key, value, ttl=None):
            store[key] = value

        svc = service(chart_routes(*self.CLOSES))
        with patch("services.market_data_service.cache_get", AsyncMock(side_effect=lambda key: store.get(key))), \
             patch("services.market_data_service.cache_set", cache_set):
            await svc.get_historical_prices(ENEL, START, END, "EUR")  # class unknown: bond conversion
            rows = await svc.get_historical_prices(ENEL, START, END, "EUR", asset_class="EQUITY")
        self.assertEqual(rows[-1]["close"], 10.078)

    async def test_portfolio_chart_of_a_share_crossing_ten_has_no_jump(self):
        holding = SimpleNamespace(symbol=ENEL, asset_class="EQUITY", original_currency="EUR",
                                  polygon_ticker=None, market_value=1007.8)
        engine = SimpleNamespace(get_portfolio_summary=AsyncMock(
            return_value=SimpleNamespace(holdings=[holding], total_market_value=1007.8)))
        svc = service(chart_routes(*self.CLOSES))
        with patch("services.market_data_service.cache_get", AsyncMock(return_value=None)), \
             patch("services.market_data_service.cache_set", AsyncMock()):
            series = await AnalyticsEngine(engine, svc)._build_portfolio_series("u1", START, END)
        self.assertEqual([round(v, 1) for v in series], [999.5, 1007.8])


class _Result:
    def __init__(self, rows):
        self._rows = rows

    def scalars(self):
        return self

    def all(self):
        return self._rows

    def scalar_one_or_none(self):
        return self._rows[0] if self._rows else None


class _Session:
    def __init__(self, assets):
        self.assets, self.added = assets, []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    def add(self, row):
        self.added.append(row)

    async def commit(self):
        pass

    async def execute(self, query):
        if query.column_descriptions[0]["entity"] is Asset:
            return _Result(self.assets)
        params = query.compile().params
        return _Result([p for p in self.added
                        if p.asset_id == params["asset_id_1"] and p.price_date == params["price_date_1"]])


def _asset(isin, cls="EQUITY", currency="EUR"):
    return Asset(id=f"id-{isin}", symbol=isin, name=isin, asset_class=cls, currency=currency)


class RefreshTestCase(unittest.IsolatedAsyncioTestCase):
    """Runs the daily task against fake pages, with a clock that sleep() advances."""

    def setUp(self):
        self.waits = []

        async def sleep(seconds):
            self.waits.append(seconds)

        patcher = patch("asyncio.sleep", sleep)
        patcher.start()
        self.addCleanup(patcher.stop)

    async def refresh(self, session, routes, now=None):
        from workers.tasks.market_data_tasks import _refresh_bond_prices

        svc = service(routes)
        real_close = svc.borsa_share_official_close
        if now:
            svc.borsa_share_official_close = lambda isin: real_close(isin, now)
        with patch("database.AsyncSessionLocal", return_value=session), \
             patch("services.market_data_service.MarketDataService", return_value=svc):
            svc_result = await _refresh_bond_prices()
        self.calls = svc._http.calls
        return svc_result


class DailyShareCloseTests(RefreshTestCase):
    CLOSES = (("20261222", 9.995), ("20261223", 10.078), ("20261224", 10.2))

    async def _stored(self, now, session=None):
        session = session or _Session([_asset(ENEL)])
        result = await self.refresh(session, chart_routes(*self.CLOSES), now)
        return result, session

    async def test_close_is_dated_with_the_trading_day_and_stored_once(self):
        morning = datetime(2026, 12, 24, 9, 0, tzinfo=timezone.utc)  # 10:00 in Italy
        first, session = await self._stored(morning)
        second, _ = await self._stored(morning, session)
        self.assertEqual((first["shares"], first["added"], second["added"]), (1, 1, 0))
        row, = session.added
        self.assertEqual((float(row.price), row.price_date), (10.078, datetime(2026, 12, 23, tzinfo=timezone.utc)))
        self.assertEqual((row.currency, row.price_type, row.source), ("EUR", "CLOSE", "BORSA_ITALIANA"))
        self.assertFalse(any(u.startswith(ETF_PAGE) for u in self.calls))

    async def test_today_counts_from_18_italian_time(self):
        for utc_hour, minute, day, close in ((16, 59, 23, 10.078), (17, 0, 24, 10.2)):
            _, session = await self._stored(datetime(2026, 12, 24, utc_hour, minute, tzinfo=timezone.utc))
            self.assertEqual((session.added[0].price_date.day, float(session.added[0].price)), (day, close))

    async def test_foreign_shares_are_left_alone(self):
        session = _Session([_asset("AAPL", currency="USD"), _asset("CBA", currency="AUD"), _asset(ENEL)])
        await self.refresh(session, chart_routes(*self.CLOSES), END)
        self.assertEqual([p.asset_id for p in session.added], [f"id-{ENEL}"])
        self.assertTrue(all(ENEL in u for u in self.calls))
        self.assertEqual(self.waits, [])


class DailyRefreshPacingTests(RefreshTestCase):
    ETF = '<strong>Closing Price</strong></span></td><td><span class="t-text -right">81.39</span>'
    ONE, TWO, THREE = "IE00B1YZSC51", "LU1900066033", "LU0274211480"

    def _session(self):
        return _Session([_asset(isin, "ETF") for isin in (self.ONE, self.TWO, self.THREE)])

    async def test_one_second_between_assets(self):
        result = await self.refresh(self._session(), {ETF_PAGE: Resp(200, self.ETF)})
        self.assertEqual((result["added"], result["refused"], self.waits), (3, 0, [1, 1]))

    async def test_refused_once_is_retried_and_stored(self):
        for headers, wait in (({}, 5), ({"Retry-After": "12"}, 12), ({"Retry-After": "3600"}, 30),
                              ({"Retry-After": "Thu, 24 Dec 2026 10:00:00 GMT"}, 5)):
            with self.subTest(headers=headers):
                self.waits.clear()
                result = await self.refresh(self._session(), {
                    f"{ETF_PAGE}{self.TWO}": [Resp(429, headers=headers), Resp(200, self.ETF)],
                    ETF_PAGE: Resp(200, self.ETF),
                })
                self.assertEqual((result["added"], result["refused"], self.waits), (3, 1, [1, wait, 1]))

    async def test_refused_twice_is_named_and_the_rest_continue(self):
        session = self._session()
        with self.assertLogs(level="WARNING") as logs:
            result = await self.refresh(session, {
                f"{ETF_PAGE}{self.TWO}": Resp(429), ETF_PAGE: Resp(200, self.ETF)})
        self.assertEqual([p.asset_id for p in session.added], [f"id-{self.ONE}", f"id-{self.THREE}"])
        self.assertEqual((result["refused"], self.waits), (2, [1, 5, 1]))
        self.assertEqual(sum(self.TWO in u for u in self.calls), 2)  # one retry only
        self.assertTrue(any(self.TWO in line for line in logs.output))


if __name__ == "__main__":
    unittest.main()
