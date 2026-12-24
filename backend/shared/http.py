"""One HTTP client for price and exchange-rate providers, shared by all API requests.

Only the API process opens it (see lifespan in main.py). Workers and scripts run their
own event loops, which cannot share a client: there shared_http() returns None and
each service creates and closes its own.
"""
from typing import Optional

import httpx

_client: Optional[httpx.AsyncClient] = None


def shared_http() -> Optional[httpx.AsyncClient]:
    return _client


def open_shared_http() -> None:
    global _client
    _client = httpx.AsyncClient(timeout=15.0, limits=httpx.Limits(max_connections=100))


async def close_shared_http() -> None:
    global _client
    client, _client = _client, None
    if client is not None:
        await client.aclose()
