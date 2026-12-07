# Proposal

## Why

The previous change (`update-value-chart-benchmarks`) removed BTC from the dashboard Portfolio Value chart entirely. The user wants BTC kept as an available comparison curve — chip visible in the legend — but disabled (line hidden) by default, so it can be toggled on with one click.

## What Changes

- `frontend/src/components/charts/PortfolioValueChart.tsx`: the chart again requests `benchmarks=SPY,BRK-B,BTC,CASH5` and lists BTC in `DEFAULT_BENCHMARKS`/`BENCHMARK_STYLES`, but the initial `visibleBenchmarks` sets `btc: false`, so the Crypto (BTC) chip renders dimmed and its line is hidden until clicked.
- Backend unchanged: API default stays `SPY,BRK-B` (BTC not in API defaults), BTC remains valid when explicitly requested.

## Capabilities

### Modified Capabilities

- `portfolio-valuation`: the dashboard Portfolio Value chart SHALL include BTC in the requested benchmark set with its toggle chip present but initially disabled, while the API default benchmark set remains without BTC.

## Impact

- Only `frontend/src/components/charts/PortfolioValueChart.tsx`. No backend change, no DB migration, no API break (4 symbols, under the 5-symbol cap).
