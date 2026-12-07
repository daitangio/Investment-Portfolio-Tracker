# Proposal

## Why

The dashboard Portfolio Value chart (`PortfolioValueChart`) always requests the comparison benchmarks `SPY,BTC,CASH5`, so the Bitcoin line ("Crypto (BTC)") is shown by default on every load. The user wants Bitcoin removed from the defaults and Berkshire Hathaway Class B (`BRK-B`) added as a comparison curve instead.

## What Changes

- Frontend `PortfolioValueChart` default benchmark set changes from `SPY,BTC,CASH5` to `SPY,BRK-B,CASH5`: BTC is no longer fetched or rendered by default; BRK-B is fetched and rendered with a stable key (`brk_b`), label "Berkshire (BRK-B)", and its own line style.
- Backend `BENCHMARK_METADATA` gains a `BRK-B` entry (key `brk_b`, label "Berkshire (BRK-B)") so the API returns a stable key/label instead of auto-generating `benchmark_brk_b`.
- Backend `GET /analytics/portfolio-value-history` default `benchmarks` query param changes from `SPY,BTC` to `SPY,BRK-B` so direct API consumers get the same defaults as the dashboard.
- BTC remains fully supported when explicitly requested (`benchmarks=...BTC...` still resolves via the `BTC → BTC-USD` mapping); only the default set changes.

## Capabilities

### Modified Capabilities

- `portfolio-valuation`: the portfolio value history endpoint and the dashboard value chart SHALL default to the benchmark set `SPY,BRK-B,CASH5` (BTC removed from defaults, BRK-B added), while still accepting any explicit benchmark list including BTC.

## Impact

- `frontend/src/components/charts/PortfolioValueChart.tsx`: default benchmarks, benchmark styles, and initial visibility map.
- `backend/routers/analytics.py`: `BENCHMARK_METADATA` and the `benchmarks` query default.
- No DB migration, no API break (query param is still a free-form comma-separated list, capped at 5 symbols).
