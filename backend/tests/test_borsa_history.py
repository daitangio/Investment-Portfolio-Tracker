"""Borsa Italiana chart-API history tests (openspec change add-borsa-italiana-btp-history).

Covers: JWT extraction from the summary-chart page, the history/period response
parsing (against the live captures in
openspec/changes/add-borsa-italiana-btp-history/fixtures/), dual-ISIN alias
resolution, ÷100 normalization, the BOND history chain ordering (Borsa chart API
first, btpfacile next, Yahoo/Polygon only as fallback), 401 token-refresh retry,
and the Redis history cache.
"""
import json
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from services.market_data_service import MarketDataService

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURES = REPO_ROOT / "openspec/changes/archive/2026-11-28-add-borsa-italiana-btp-history/fixtures"
SUMMARY_HTML = (FIXTURES / "grafici_summary_chart_page.html").read_text(encoding="utf-8")
HISTORY_MAX = json.loads((FIXTURES / "grafici_history_MAX_IT0005622128.json").read_text(encoding="utf-8"))
HISTORY_UNKNOWN = json.loads((FIXTURES / "grafici_history_unknown_isin.json").read_text(encoding="utf-8"))

GRAFICI = "https://grafici.borsaitaliana.it"
START = datetime(2026, 10, 1, tzinfo=timezone.utc)
END = datetime(2026, 11, 28, tzinfo=timezone.utc)


class FakeResp:
    def __init__(self, status_code: int, text: str = "", payload=None):
        self.status_code = status_code
        self.text = text
        self._payload = payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise Exception(f"HTTP {self.status_code}")

    def json(self):
        if self._payload is None:
            raise ValueError("no json")
        return self._payload


class FakeHttp:
    """Routes: list of (url-prefix, resp-or-callable). A callable receives
    (url, headers, params) so tests can script sequences (e.g. 401 then 200)."""

    def __init__(self, routes: dict):
        self.routes = routes
        self.calls: list[dict] = []

    async def get(self, url, headers=None, params=None):
        self.calls.append({"url": url, "headers": headers or {}, "params": params or {}})
        for prefix, resp in self.routes.items():
            if url.startswith(prefix):
                return resp(url, headers or {}, params or {}) if callable(resp) else resp
        return FakeResp(404)


def grafici_service(routes) -> MarketDataService:
    svc = MarketDataService.__new__(MarketDataService)
    svc._bond_segment_cache = {}
    svc._asx_symbols = set()
    svc._http = FakeHttp(routes)
    return svc


async def _cache_none(_key):
    return None


async def _cache_noop(_key, _value, ttl=None):
    return None


def make_grafici_routes(payload=HISTORY_MAX, token_html=SUMMARY_HTML):
    return {
        f"{GRAFICI}/summary-chart/": FakeResp(200, token_html),
        f"{GRAFICI}/api/instruments/": FakeResp(200, payload=payload),
    }


class GraficiTokenTests(unittest.TestCase):
    def test_parse_token_from_summary_chart_fixture(self):
        self.assertEqual(MarketDataService._parse_grafici_token(SUMMARY_HTML), "<SANITIZED_JWT>")

    def test_parse_token_garbage_returns_none(self):
        self.assertIsNone(MarketDataService._parse_grafici_token("<html>nope</html>"))


class GraficiHistoryParseTests(unittest.TestCase):
    def test_parse_max_fixture_filters_to_range(self):
        rows = MarketDataService._parse_grafici_history(HISTORY_MAX, START, END)
        self.assertTrue(rows)
        self.assertTrue(all("2026-10-01" <= r["date"] <= "2026-11-28" for r in rows))
        first = rows[0]
        self.assertEqual(set(first), {"date", "open", "high", "low", "close", "volume"})
        # parser keeps raw % of nominal; normalization happens in _borsa_italiana_history
        self.assertGreater(first["close"], 10)

    def test_parse_full_range_matches_fixture_length(self):
        rows = MarketDataService._parse_grafici_history(
            HISTORY_MAX, datetime(2024, 1, 1, tzinfo=timezone.utc), datetime(2027, 1, 1, tzinfo=timezone.utc)
        )
        self.assertEqual(len(rows), len(HISTORY_MAX["history"]["historyDt"]))
        self.assertEqual(rows[0]["date"], "2024-11-14")
        self.assertEqual(rows[-1]["date"], "2026-11-27")

    def test_parse_unknown_isin_status_2304_returns_empty(self):
        self.assertEqual(HISTORY_UNKNOWN.get("history"), None)
        self.assertEqual(MarketDataService._parse_grafici_history(HISTORY_UNKNOWN, START, END), [])

    def test_parse_drops_bad_rows(self):
        data = {"history": {"historyDt": [
            {"dt": "20261028", "openPx": 99.5, "highPx": 99.6, "lowPx": 99.4, "closePx": 99.57, "qty": 100.0},
            {"dt": "2026102", "closePx": 99.0},          # malformed dt
            {"dt": "20261029", "closePx": None},          # missing close
            {"dt": "20200101", "closePx": 99.0},          # out of range
        ]}}
        rows = MarketDataService._parse_grafici_history(data, START, END)
        self.assertEqual([r["date"] for r in rows], ["2026-10-28"])
        self.assertEqual(rows[0]["volume"], 100.0)


class BorsaItalianaHistoryTests(unittest.IsolatedAsyncioTestCase):
    async def test_history_normalized_and_token_sent(self):
        svc = grafici_service(make_grafici_routes())
        rows = await svc._borsa_italiana_history("IT0005622128", START, END)
        self.assertTrue(rows)
        # ÷100: raw closePx ~99.5 → ~0.995 EUR per EUR of nominal
        self.assertTrue(all(0 < r["close"] < 10 for r in rows))
        api_call = next(c for c in svc._http.calls if "/api/instruments/" in c["url"])
        self.assertIn("IT0005622128,XMIL,ISIN", api_call["url"])
        self.assertEqual(api_call["params"], {"period": "MAX"})
        self.assertEqual(api_call["headers"].get("Authorization"), "Bearer <SANITIZED_JWT>")
        chart_call = next(c for c in svc._http.calls if "/summary-chart/" in c["url"])
        self.assertIn("IT0005622128-MOTX", chart_call["url"])

    async def test_history_alias_resolution_uses_market_isin(self):
        svc = grafici_service(make_grafici_routes())
        rows = await svc._borsa_italiana_history("IT0005713539", START, END)  # placement ISIN
        self.assertTrue(rows)
        self.assertTrue(any("IT0005713547,XMIL,ISIN" in c["url"] for c in svc._http.calls))
        self.assertFalse(any("IT0005713539,XMIL,ISIN" in c["url"] for c in svc._http.calls))

    async def test_history_unknown_isin_returns_empty(self):
        svc = grafici_service(make_grafici_routes(payload=HISTORY_UNKNOWN))
        self.assertEqual(await svc._borsa_italiana_history("IT9999999999", START, END), [])

    async def test_history_401_refreshes_token_and_retries(self):
        state = {"n": 0}

        def api(url, headers, params):
            state["n"] += 1
            if state["n"] == 1:
                return FakeResp(401, "")
            return FakeResp(200, payload=HISTORY_MAX)

        svc = grafici_service({
            f"{GRAFICI}/summary-chart/": FakeResp(200, SUMMARY_HTML),
            f"{GRAFICI}/api/instruments/": api,
        })
        rows = await svc._borsa_italiana_history("IT0005622128", START, END)
        self.assertTrue(rows)
        self.assertEqual(state["n"], 2)
        chart_calls = [c for c in svc._http.calls if "/summary-chart/" in c["url"]]
        self.assertEqual(len(chart_calls), 2)  # token re-fetched after the 401

    async def test_history_waf_down_returns_empty(self):
        svc = grafici_service({f"{GRAFICI}/": FakeResp(403, "")})
        self.assertEqual(await svc._borsa_italiana_history("IT0005622128", START, END), [])


class HistoryChainTests(unittest.IsolatedAsyncioTestCase):
    def _yahoo_chart(self):
        return FakeResp(200, payload={
            "chart": {"result": [{
                "timestamp": [int(datetime(2026, 11, 20, tzinfo=timezone.utc).timestamp())],
                "indicators": {"quote": [{
                    "open": [99.0], "high": [99.5], "low": [98.5], "close": [99.2], "volume": [10],
                }]},
            }], "error": None}
        })

    async def test_bond_history_uses_borsa_first_yahoo_not_queried(self):
        svc = grafici_service({
            **make_grafici_routes(),
            "https://query1.finance.yahoo.com/": self._yahoo_chart(),
            "https://api.polygon.io/": FakeResp(200, payload={"results": []}),
        })
        rows = await svc._get_equity_history("IT0005622128", START, END, "EUR", asset_class="BOND")
        self.assertTrue(rows)
        self.assertTrue(any("/api/instruments/" in c["url"] for c in svc._http.calls))
        self.assertFalse(any("finance.yahoo" in c["url"] or "polygon.io" in c["url"] for c in svc._http.calls))

    async def test_bond_history_falls_back_to_yahoo_when_borsa_fails(self):
        svc = grafici_service({
            f"{GRAFICI}/": FakeResp(403, ""),
            "https://query1.finance.yahoo.com/": self._yahoo_chart(),
        })
        rows = await svc._get_equity_history("IT0005622128", START, END, "EUR", asset_class="BOND")
        # Yahoo fallback ran and its raw quote was ÷100-normalized for BOND
        self.assertEqual(len(rows), 1)
        self.assertAlmostEqual(rows[0]["close"], 0.992)
        self.assertTrue(any("finance.yahoo" in c["url"] for c in svc._http.calls))

    async def test_bond_history_uses_btpfacile_hook_between_borsa_and_yahoo(self):
        svc = grafici_service({
            f"{GRAFICI}/": FakeResp(403, ""),
            "https://query1.finance.yahoo.com/": self._yahoo_chart(),
        })
        called = []

        async def fake_btpfacile_history(isin, start, end):
            called.append(isin)
            return [{"date": "2026-11-20", "open": 0.99, "high": 0.99, "low": 0.99, "close": 0.99, "volume": 0}]

        svc._btpfacile_history = fake_btpfacile_history  # lands with add-btpfacile-btp-fallback 5.x
        rows = await svc._get_equity_history("IT0005622128", START, END, "EUR", asset_class="BOND")
        self.assertEqual(called, ["IT0005622128"])
        self.assertEqual(rows[0]["close"], 0.99)
        self.assertFalse(any("finance.yahoo" in c["url"] for c in svc._http.calls))

    async def test_non_bond_symbol_never_touches_grafici(self):
        svc = grafici_service({
            f"{GRAFICI}/": FakeResp(200, payload=HISTORY_MAX),
            "https://query1.finance.yahoo.com/": self._yahoo_chart(),
        })
        rows = await svc._get_equity_history("AAPL", START, END, "USD", asset_class="EQUITY")
        self.assertEqual(len(rows), 1)
        self.assertAlmostEqual(rows[0]["close"], 99.2)  # equities are NOT ÷100
        self.assertFalse(any("grafici.borsaitaliana" in c["url"] for c in svc._http.calls))

    async def test_get_historical_prices_caches_final_rows(self):
        svc = grafici_service(make_grafici_routes())
        stored = {}

        async def fake_cache_get(key):
            entry = stored.get(key)
            return entry[0] if entry else None

        async def fake_cache_set(key, value, ttl=None):
            stored[key] = (value, ttl)

        with patch("services.market_data_service.cache_get", new=fake_cache_get), \
             patch("services.market_data_service.cache_set", new=fake_cache_set):
            rows1 = await svc.get_historical_prices("IT0005622128", START, END, "EUR", asset_class="BOND")
            n_calls = len(svc._http.calls)
            rows2 = await svc.get_historical_prices("IT0005622128", START, END, "EUR", asset_class="BOND")
        self.assertEqual(rows1, rows2)
        self.assertEqual(len(svc._http.calls), n_calls)  # second call served from cache
        hist_keys = [k for k in stored if k.startswith("market:history:IT0005622128")]
        self.assertEqual(len(hist_keys), 1)
        self.assertEqual(stored[hist_keys[0]][0], rows1)
        self.assertEqual(stored[hist_keys[0]][1], 3600 * 6)  # 6h TTL preserved


if __name__ == "__main__":
    unittest.main()
