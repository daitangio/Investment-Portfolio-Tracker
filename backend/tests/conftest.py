import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@pytest.fixture(autouse=True)
def _fresh_market_data_state():
    """Page types and the chart token are remembered per process: start each test without them."""
    from services.market_data_service import MarketDataService

    MarketDataService._bond_segment_cache.clear()
    MarketDataService._grafici_token = None
    MarketDataService._grafici_token_at = 0.0
