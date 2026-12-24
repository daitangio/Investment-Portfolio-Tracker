import asyncio
import unittest
from unittest.mock import patch

import httpx
from pydantic import SecretStr

import main
from fastapi.testclient import TestClient
from services import market_data_service as mds
from services.market_data_service import MarketDataService

BOND = "IT0005622128"
BOND_PAGE = '<div class="summary-value"><span class="-formatPrice"><strong>99.50</strong></span></div>'


class _Provider:
    """Answers after a short delay and records how many requests overlap."""

    def __init__(self, answer, delay=0.01):
        self.answer, self.delay = answer, delay
        self.running = self.peak = 0
        self.urls = []

    async def __call__(self, request):
        self.urls.append(str(request.url))
        self.running += 1
        self.peak = max(self.peak, self.running)
        await asyncio.sleep(self.delay)
        self.running -= 1
        return self.answer(request)

    def service(self):
        return MarketDataService(httpx.AsyncClient(transport=httpx.MockTransport(self)))


def _yahoo(request):
    return httpx.Response(200, json={"chart": {"result": [{"meta": {"regularMarketPrice": 10.0}}]}})


class ConcurrencyTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        keys = patch.object(mds.settings, "polygon_api_key", SecretStr(""))
        keys.start()
        self.addCleanup(keys.stop)

    async def test_other_providers_overlap_up_to_six(self):
        provider = _Provider(_yahoo)
        symbols = [f"SYM{i}" for i in range(12)]
        prices = await provider.service()._get_batch_equity_prices(symbols)
        self.assertEqual(prices, dict.fromkeys(symbols, 10.0))
        self.assertEqual(provider.peak, 6)

    async def test_borsa_italiana_overlaps_up_to_two(self):
        provider = _Provider(lambda request: httpx.Response(200, text=BOND_PAGE))
        shares = [f"IT000{i:06d}0" for i in range(12)]
        meta = {
            s: {"asset_class": cls} for s, cls in zip(shares, ["BOND", "ETF", "EQUITY"] * 4)
        }
        prices = await provider.service()._get_batch_equity_prices(shares, dict.fromkeys(shares, "EUR"), meta)
        self.assertEqual(len(prices), 12)
        self.assertEqual(provider.peak, 2)

    async def test_one_failure_or_refusal_leaves_the_others_priced(self):
        def answer(request):
            if "BAD" in str(request.url):
                raise httpx.ConnectError("down", request=request)
            if "borsaitaliana" in request.url.host:
                return httpx.Response(429)
            return _yahoo(request) if "yahoo" in request.url.host else httpx.Response(404)

        share = "IT0003128367"
        svc = _Provider(answer).service()
        prices = await svc._get_batch_equity_prices(
            ["AAA", "BAD", share, "BBB"], {share: "EUR"}, {share: {"asset_class": "EQUITY"}}
        )
        self.assertEqual(prices, {"AAA": 10.0, "BBB": 10.0, share: 10.0})  # the share through its fallback
        self.assertEqual(svc.refused_requests, 1)

    async def test_unexpected_error_leaves_the_others_priced(self):
        svc = _Provider(_yahoo).service()
        real = svc._get_equity_price

        async def price(sym, *args, **kwargs):
            if sym == "BAD":
                raise ValueError("bug")
            return await real(sym, *args, **kwargs)

        with patch.object(svc, "_get_equity_price", price):
            self.assertEqual(await svc._get_batch_equity_prices(["AAA", "BAD"]), {"AAA": 10.0})


class BondPageOrderTests(unittest.IsolatedAsyncioTestCase):
    async def _price(self, name, working_segment):
        """Price a bond that only has a page of one type; returns the types requested."""
        def answer(request):
            if f"/mot/{working_segment}/" in request.url.path:
                return httpx.Response(200, text=BOND_PAGE)
            return httpx.Response(404)

        provider = _Provider(answer, delay=0)
        # A new service each time, as for each API request
        prices = await provider.service()._get_batch_equity_prices(
            [BOND], {BOND: "EUR"}, {BOND: {"asset_class": "BOND", "name": name}}
        )
        self.assertEqual(prices, {BOND: 0.995})
        return [url.split("/mot/")[1].split("/")[0] for url in provider.urls]

    async def test_suggested_type_is_the_only_request(self):
        self.assertEqual(await self._price("BOT ZC SEP27", "bot"), ["bot"])

    async def test_wrong_suggestion_falls_through_and_is_remembered(self):
        first = await self._price("BTPVAL 27OT31", "btp-valore")
        self.assertEqual((first[0], first[-1]), ("btp", "btp-valore"))
        self.assertEqual(await self._price("BTPVAL 27OT31", "btp-valore"), ["btp-valore"])


class ExampleKeyTests(unittest.IsolatedAsyncioTestCase):
    async def _requests(self, key):
        from datetime import datetime, timezone

        seen = []

        def handler(request):
            seen.append((request.url.host, f"{request.url} {request.headers.get('Authorization', '')}"))
            return httpx.Response(404)

        svc = MarketDataService(httpx.AsyncClient(transport=httpx.MockTransport(handler)))
        with patch.multiple(mds.settings, polygon_api_key=SecretStr(key), coingecko_api_key=SecretStr(key)):
            start, end = datetime(2026, 1, 1, tzinfo=timezone.utc), datetime(2026, 2, 1, tzinfo=timezone.utc)
            await svc._get_equity_price("AAA")
            await svc._get_equity_history("AAA", start, end)
            await svc._get_batch_crypto_prices(["BTC"])
        return seen

    async def test_example_keys_are_never_sent(self):
        seen = await self._requests("your-polygon-api-key")
        self.assertNotIn("api.polygon.io", [host for host, _ in seen])
        self.assertFalse([text for _, text in seen if "your-" in text])
        self.assertIn("api.coingecko.com", [host for host, _ in seen])  # works without a key

    async def test_real_keys_are_sent(self):
        seen = await self._requests("real-key")
        for host in ("api.polygon.io", "api.coingecko.com"):
            self.assertTrue([1 for h, text in seen if h == host and "real-key" in text], host)


class AllocationRouteTests(unittest.TestCase):
    def test_route_is_gone_and_analytics_still_has_the_allocation(self):
        self.assertEqual(TestClient(main.app).get("/api/v1/analytics/allocation").status_code, 404)
        schema = main.app.openapi()
        ref = schema["paths"]["/api/v1/analytics/"]["get"]["responses"]["200"]["content"]["application/json"]["schema"]["$ref"]
        fields = schema["components"]["schemas"][ref.split("/")[-1]]["properties"]
        self.assertIn("allocation", fields)


if __name__ == "__main__":
    unittest.main()
