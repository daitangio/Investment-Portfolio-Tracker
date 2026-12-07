# Tasks

- [x] Add `BRK-B` entry to `BENCHMARK_METADATA` in `backend/routers/analytics.py`
- [x] Change `benchmarks` query default to `SPY,BRK-B` on `/analytics/portfolio-value-history`
- [x] Update `DEFAULT_BENCHMARKS`, `BENCHMARK_STYLES`, `visibleBenchmarks`, and the `benchmarks` query param in `frontend/src/components/charts/PortfolioValueChart.tsx` (drop BTC, add BRK-B)
- [x] Verify: frontend `make type-check` and backend `make test` pass
