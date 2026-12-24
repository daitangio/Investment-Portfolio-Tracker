import sys
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx

import main
from database import get_db
from services.fx_service import FXService
from services.market_data_service import MarketDataService
from shared import http as shared
from shared.auth import get_current_user
from shared.models import Asset, Transaction

RealClient = httpx.AsyncClient


def _provider(request):
    """Yahoo answers every quote and rate; nothing else exists."""
    if request.url.host == "query1.finance.yahoo.com":
        return httpx.Response(200, json={"chart": {"result": [{
            "meta": {"regularMarketPrice": 100.0, "currency": "USD"},
            "timestamp": [1], "indicators": {"quote": [{"close": [0.9]}]},
        }]}})
    return httpx.Response(404)


class _Rows:
    def __init__(self, rows):
        self.rows = rows

    def all(self):
        return self.rows

    def scalars(self):
        return self

    def __iter__(self):
        return iter(self.rows)

    def scalar(self):
        return None


class _Db:
    """One account holding ten US shares."""

    asset = Asset(id="a1", symbol="ABC", name="ABC", asset_class="EQUITY", currency="USD")
    buy = Transaction(
        id="t1", account_id="acct", user_id="u1", asset_id="a1", transaction_type="BUY", status="SETTLED",
        quantity=Decimal("10"), price_per_unit=Decimal("50"), fees=Decimal("0"), currency="USD",
        fx_rate_to_eur=Decimal("0.9"), transacted_at=datetime(2026, 1, 2, tzinfo=timezone.utc),
    )

    async def execute(self, query):
        entities = [c.get("entity") for c in query.column_descriptions]
        if entities == [Transaction, Asset]:
            return _Rows([(self.buy, self.asset)])
        if entities == [Asset]:
            return _Rows([self.asset])
        if query.column_descriptions[0]["name"] == "id":
            return _Rows([("acct",)])
        return _Rows([])


class SharedClientTests(unittest.IsolatedAsyncioTestCase):
    async def test_shared_client_stays_open_and_owned_one_is_closed(self):
        for service in (MarketDataService, FXService):
            with self.subTest(service=service.__name__):
                async with RealClient() as client:
                    svc = service(client)
                    self.assertIs(svc._http, client)
                    await svc.close()
                    self.assertFalse(client.is_closed)
                own = service()
                await own.close()
                self.assertTrue(own._http.is_closed)

    async def test_without_the_api_process_there_is_no_shared_client(self):
        self.assertIsNone(shared.shared_http())
        shared.open_shared_http()
        client = shared.shared_http()
        await shared.close_shared_http()
        self.assertTrue(client.is_closed)
        self.assertIsNone(shared.shared_http())

    async def test_api_opens_the_client_at_startup_and_closes_it_at_shutdown(self):
        settings = SimpleNamespace(check_secrets=lambda: None)
        with (
            patch.object(main, "settings", settings),
            patch.object(main, "ensure_schema", AsyncMock()) as ensure_schema,
            patch.object(main, "engine", SimpleNamespace(dispose=AsyncMock())) as engine,
        ):
            async with main.lifespan(main.app):
                client = shared.shared_http()
                self.assertFalse(client.is_closed)
            ensure_schema.assert_awaited_once_with(engine)
        self.assertTrue(client.is_closed)

    async def test_fifty_summary_requests_create_one_client(self):
        created = []

        def client(**kwargs):
            created.append(RealClient(transport=httpx.MockTransport(_provider), **kwargs))
            return created[-1]

        user = SimpleNamespace(id="u1", cost_basis_method="FIFO")
        overrides = {get_current_user: lambda: user, get_db: lambda: _Db()}
        miss = AsyncMock(return_value=None)
        with (
            patch.dict(main.app.dependency_overrides, overrides),
            patch("httpx.AsyncClient", client),
            patch.multiple("services.market_data_service", cache_get=miss, cache_set=miss),
            patch.multiple("services.fx_service", cache_get=miss, cache_set=miss),
            patch.multiple("services.portfolio_engine", cache_get=miss, cache_set=miss),
        ):
            shared.open_shared_http()
            try:
                async with RealClient(transport=httpx.ASGITransport(main.app), base_url="http://test") as api:
                    for _ in range(50):
                        resp = await api.get("/api/v1/portfolio/summary", params={"currency": "USD"})
                        self.assertEqual(resp.status_code, 200)
                        self.assertEqual(resp.json()["total_market_value"], 1000.0)
                self.assertEqual(len(created), 1)
                self.assertFalse(created[0].is_closed)
            finally:
                await shared.close_shared_http()
        self.assertTrue(created[0].is_closed)


if __name__ == "__main__":
    unittest.main()
