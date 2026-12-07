# Delta: Portfolio Valuation

## ADDED Requirements

### Requirement: Default benchmark set for portfolio value history excludes BTC and includes BRK-B
The `GET /analytics/portfolio-value-history` endpoint SHALL default the `benchmarks` query parameter to `SPY,BRK-B` (previously `SPY,BTC`), and the dashboard Portfolio Value chart SHALL request `SPY,BRK-B,CASH5` by default. BRK-B SHALL be resolved to the Yahoo/Polygon ticker `BRK-B` and reported with key `brk_b` and label "Berkshire (BRK-B)" via `BENCHMARK_METADATA`. BTC SHALL remain a valid explicit benchmark (mapped to `BTC-USD`) whenever a client passes it in the `benchmarks` list; only the default set changes.

#### Scenario: Default API call returns SPY and BRK-B curves, not BTC
- **WHEN** `GET /analytics/portfolio-value-history?period=1Y` is called without a `benchmarks` parameter
- **THEN** the response `benchmarks` metadata contains keys `sp500` and `brk_b` and does not contain `btc`

#### Scenario: Dashboard chart requests the new default set
- **WHEN** the dashboard Portfolio Value chart loads
- **THEN** it requests `benchmarks=SPY,BRK-B,CASH5` and renders legend chips for S&P 500, Berkshire (BRK-B), and Cash 5%, with no Crypto (BTC) chip by default

#### Scenario: BTC still works when explicitly requested
- **WHEN** `GET /analytics/portfolio-value-history?benchmarks=SPY,BTC` is called
- **THEN** the response `benchmarks` metadata contains the `btc` key with label "Crypto (BTC)"
