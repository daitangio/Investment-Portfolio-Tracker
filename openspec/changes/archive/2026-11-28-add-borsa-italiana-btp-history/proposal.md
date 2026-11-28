# Proposal

## Why

Historical daily prices for Italian government bonds (BTP/BOT/CCT/CTZ) are not available on Yahoo Finance or Polygon — those providers have no series for MOT-listed bond ISINs, so `get_historical_prices` returns an empty list for every BOND asset. That breaks the `/api/v1/market-data/prices/{symbol}/history` endpoint, period-return analytics (`routers/portfolio.py`), and the portfolio time series in `analytics_engine.py` for any bond holding. Borsa Italiana itself publishes the full daily history per instrument through its chart API (`grafici.borsaitaliana.it/api/instruments/{ISIN},XMIL,ISIN/history/period`), which the spot-price path already relies on via the MOT scheda pages. Historical data should come from Borsa Italiana first, with Yahoo/Polygon kept only as a fallback.

## What Changes

- For BOND/ISIN symbols, `get_historical_prices` tries the Borsa Italiana chart history API **first**, before Polygon/Yahoo: new `_borsa_italiana_history(isin, start, end)` on `MarketDataService` hitting `grafici.borsaitaliana.it/api/instruments/{market-ISIN},XMIL,ISIN/history/period`, applying the same `_market_isin` dual-ISIN alias resolution and the same ÷100 normalization as spot prices.
- Yahoo/Polygon remain in the chain strictly as fallback for BOND history (they return nothing for MOT ISINs today, but the chain order changes only for BOND/ISIN symbols; equities and ETFs are untouched).
- When the Borsa chart API also fails, the btpfacile.it per-ISIN page (embedded daily quote series) is the next fallback — that extension is captured separately inside the existing `add-btpfacile-btp-fallback` change; this change only defines the chain position (Borsa → btpfacile → Yahoo/Polygon).
- Rows returned keep the existing shape `{date, open, high, low, close, volume}` normalized to EUR per EUR of nominal, so `_normalize_history_rows` and the 6h Redis cache in `get_historical_prices` apply unchanged.
- Tests with captured JSON/HTML fixtures, mirroring `tests/test_borsa_italiana.py` / `tests/test_btpfacile.py`.

## Capabilities

### New Capabilities
(none — this extends an existing capability)

### Modified Capabilities
- `bond-market-data`: the historical-price chain for BOND/ISIN symbols gains a Borsa Italiana chart-API step ahead of Yahoo/Polygon (Yahoo/Polygon become fallback-only for bonds), with the same ÷100 normalization and dual-ISIN alias resolution as spot prices.

## Impact

- `backend/services/market_data_service.py`: new `_borsa_italiana_history()` fetch/parse method (chart API session + JWT handling) and chain wiring in `_get_equity_history` for BOND/ISIN symbols.
- `backend/tests/test_borsa_italiana.py` (or a new `test_borsa_history.py`): fixture-based tests for the chart-API response parsing, alias resolution, ÷100 normalization, chain ordering (Borsa first, Yahoo only as fallback), and failure tolerance.
- Depends on `add-btpfacile-btp-fallback` for the btpfacile history fallback step that sits between Borsa and Yahoo in the chain.
- No API, schema, or frontend changes: the history endpoint's response shape is unchanged.
