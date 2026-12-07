# Delta: Portfolio Valuation

## MODIFIED Requirements

### Requirement: Default benchmark set for portfolio value history excludes BTC and includes BRK-B
The `GET /analytics/portfolio-value-history` endpoint SHALL default the `benchmarks` query parameter to `SPY,BRK-B` (previously `SPY,BTC`). The dashboard Portfolio Value chart SHALL request `SPY,BRK-B,BTC,CASH5`: BRK-B SHALL be reported with key `brk_b` and label "Berkshire (BRK-B)" via `BENCHMARK_METADATA`, and BTC SHALL remain in the requested set with its legend chip present but toggled OFF by default (`visibleBenchmarks.btc = false`), so the BTC curve is fetched but hidden until the user enables it. BTC SHALL remain a valid explicit benchmark (mapped to `BTC-USD`) whenever a client passes it in the `benchmarks` list.

#### Scenario: Default API call returns SPY and BRK-B curves, not BTC
- **WHEN** `GET /analytics/portfolio-value-history?period=1Y` is called without a `benchmarks` parameter
- **THEN** the response `benchmarks` metadata contains keys `sp500` and `brk_b` and does not contain `btc`

#### Scenario: Dashboard chart requests the new default set
- **WHEN** the dashboard Portfolio Value chart loads
- **THEN** it requests `benchmarks=SPY,BRK-B,BTC,CASH5` and renders legend chips for S&P 500, Berkshire (BRK-B), Crypto (BTC), and Cash 5%, with the Crypto (BTC) chip present but disabled and its line hidden by default

#### Scenario: BTC still works when explicitly requested
- **WHEN** `GET /analytics/portfolio-value-history?benchmarks=SPY,BTC` is called
- **THEN** the response `benchmarks` metadata contains the `btc` key with label "Crypto (BTC)"
