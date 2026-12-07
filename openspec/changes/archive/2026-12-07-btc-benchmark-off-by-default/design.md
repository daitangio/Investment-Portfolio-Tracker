# Design

## Context

`PortfolioValueChart.tsx` already has per-benchmark visibility state (`visibleBenchmarks`) and toggle chips: a benchmark whose key maps to `false` is fetched (it is in the `benchmarks` query param) and shown as a dimmed chip, but its `<Line>` is not rendered (`activeBenchmarks` filters out `false`). So "kept but disabled by default" is exactly `btc: false` plus keeping `BTC` in the request and in `DEFAULT_BENCHMARKS`/`BENCHMARK_STYLES`.

## Changes

Only `frontend/src/components/charts/PortfolioValueChart.tsx`:

1. `DEFAULT_BENCHMARKS`: restore `{ key: "btc", symbol: "BTC", label: "Crypto (BTC)" }`.
2. `BENCHMARK_STYLES`: restore `btc: { color: "#a16207", width: 3 }`.
3. Initial `visibleBenchmarks`: `{ sp500: true, brk_b: true, btc: false, cash_5: true }`.
4. Query param: `benchmarks=SPY,BRK-B,BTC,CASH5` (4 symbols, under the backend cap of 5).

Backend needs no change: API default stays `SPY,BRK-B`; explicit `BTC` requests still resolve via `BTC → BTC-USD`.

## Decisions

- BTC data is still fetched so toggling the chip is instant (no refetch); only its line is hidden.
- API default intentionally keeps BTC out ("not enabled by default" at every layer), while the dashboard fetches it for one-click toggling.

## Risks

- None: visibility is client-side component state; cache keys already include the benchmark list.
