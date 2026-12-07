# Design

## Context

The dashboard Portfolio Value chart (`frontend/src/components/charts/PortfolioValueChart.tsx`) hardcodes `benchmarks=SPY,BTC,CASH5` in its query params and lists BTC in `DEFAULT_BENCHMARKS`, `BENCHMARK_STYLES`, and the initial `visibleBenchmarks` state. The backend (`backend/routers/analytics.py`) defaults the `benchmarks` query param to `SPY,BTC` and maps symbols to stable keys/labels via `BENCHMARK_METADATA`; unknown symbols fall back to an auto-generated `benchmark_<symbol>` key and the raw symbol as label. Benchmark price history is fetched through `MarketDataService.get_historical_prices` (Polygon first, then Yahoo), which already serves `BRK-B` — no provider changes needed.

## Changes

1. `backend/routers/analytics.py`
   - Add `"BRK-B": {"key": "brk_b", "label": "Berkshire (BRK-B)"}` to `BENCHMARK_METADATA` (BTC/CASH entries stay, so explicit requests keep their labels).
   - Change the endpoint default to `benchmarks: str = Query("SPY,BRK-B", ...)`.
2. `frontend/src/components/charts/PortfolioValueChart.tsx`
   - `DEFAULT_BENCHMARKS`: replace the `btc` entry with `{ key: "brk_b", symbol: "BRK-B", label: "Berkshire (BRK-B)" }`.
   - `BENCHMARK_STYLES`: replace the `btc` style with `brk_b: { color: "#ec4899", width: 2.25 }` (distinct from the blue SPY, green portfolio, and white cash lines).
   - Initial `visibleBenchmarks`: `{ sp500: true, brk_b: true, cash_5: true }`.
   - Query param: `benchmarks=SPY,BRK-B,CASH5`.

## Decisions

- BTC is removed from the defaults entirely (not merely hidden) so its history is not fetched and no chip is shown; it stays available by editing the param or calling the API with `BTC` explicitly.
- Response caching is keyed by the benchmark list, so the new default set does not collide with stale `SPY,BTC,CASH5` cache entries.

## Risks

- None significant: the `benchmarks` param remains a free-form list (cap 5), so existing clients passing explicit lists are unaffected.
