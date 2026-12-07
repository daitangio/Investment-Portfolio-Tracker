# Portfolio Valuation Specification

## Purpose

Defines how the portfolio engine values holdings and computes cost basis, market value, and unrealized P/L in the user's display currency, with the EUR reporting base and frozen historical FX rates.

## Requirements

### Requirement: Cost basis displayed in lot currency when it matches display currency
The system SHALL compute cost basis in the display currency directly from the lot's original currency when the two match (e.g. EUR asset displayed in EUR), without routing through the EUR pivot. This prevents FX-rate drift between the historical acquisition rate and the current rate from distorting the displayed cost basis. When display and lot currencies differ, cost basis SHALL use the frozen historical rate between them at the acquisition date.

#### Scenario: EUR bond cost basis shown in EUR
- **WHEN** a holding of 3000 EUR nominal of IT0005735201 was bought at 100% (cost 3000 EUR, no fees) and the display currency is EUR
- **THEN** the displayed total_cost_basis is exactly 3000.00 EUR, not 3000 × fx_hist / fx_current (e.g. 2907.60)

#### Scenario: AUD display still uses historical FX
- **WHEN** the same EUR holding is displayed in AUD
- **THEN** the cost basis in AUD uses the historical EUR→AUD rate at the acquisition date (e.g. 3000 × 1.65 = 4950 AUD), consistent with the frozen historical FX rate stored per transaction

### Requirement: Unrealized gain consistent between holding and portfolio totals
The system SHALL compute per-holding unrealized gain as `market_value_display − cost_basis_display` (both in display currency), so holding-level gains always sum to the portfolio-level total_unrealized_gain in the same currency.

#### Scenario: Holding gain matches total gain
- **WHEN** a portfolio has a single holding with market_value 3051 EUR and cost_basis 3000 EUR displayed in EUR
- **THEN** the holding's unrealized_gain is +51 EUR and total_unrealized_gain is also +51 EUR

### Requirement: Market value uses current FX for both legs
The system SHALL compute market value by converting the current price from the asset's quote currency to EUR at the current rate, then to the display currency at the current rate, so the round-trip cancels and market value equals quantity × price in the asset's currency when display matches.

#### Scenario: Market value unaffected by FX drift
- **WHEN** a holding of 3000 EUR nominal is priced at 1.017 EUR per EUR nominal and displayed in EUR
- **THEN** market_value is 3051 EUR regardless of the EUR→AUD exchange rate

### Requirement: Portfolio summary exposes net cash balance in the EUR base
The portfolio summary response SHALL include a `cash_balance` field equal to the sum of net amounts of `DEPOSIT` transactions minus the sum of net amounts of `WITHDRAWAL` transactions across the selected accounts. Cash transactions are identified by transaction type with no linked asset (`asset_id` IS NULL), and amounts SHALL be taken from the EUR reporting base (`net_amount_eur`, falling back to `net_amount × fx_rate_to_eur`). The value MAY be negative and SHALL NOT be clamped by the backend.

#### Scenario: Deposits only
- **WHEN** an account has a DEPOSIT with net_amount_eur 10,000 and no WITHDRAWAL, and the display currency is EUR
- **THEN** the summary returns cash_balance 10,000

#### Scenario: Deposits net of withdrawals
- **WHEN** an account has a DEPOSIT of 10,000 EUR and a WITHDRAWAL of 2,500 EUR, displayed in EUR
- **THEN** the summary returns cash_balance 7,500

#### Scenario: Non-cash transactions are excluded
- **WHEN** the account has BUY, SELL, DIVIDEND, FEE, or INTEREST transactions but no DEPOSIT or WITHDRAWAL
- **THEN** the summary returns cash_balance 0

#### Scenario: Negative net is returned unclamped
- **WHEN** withdrawals exceed deposits by 1,000 EUR
- **THEN** the summary returns cash_balance -1,000

### Requirement: Cash balance is converted to the display currency and scoped like the summary
The `cash_balance` SHALL be converted from the EUR base to the requested display currency at the current FX rate, and SHALL aggregate only the accounts selected for the summary (explicit account_ids, or the user's active accounts by default), considering only transactions on or before the summary as-of timestamp.

#### Scenario: Display currency conversion
- **WHEN** the net cash of 7,500 EUR is displayed in USD
- **THEN** cash_balance equals 7,500 × the current EUR→USD rate

#### Scenario: No cash transactions at all
- **WHEN** the selected accounts have no DEPOSIT or WITHDRAWAL transactions
- **THEN** the summary returns cash_balance 0

#### Scenario: Account scoping matches the summary
- **WHEN** the summary is requested with explicit account_ids
- **THEN** cash_balance aggregates only those accounts; with no account_ids it aggregates the user's active accounts, matching the holdings scope

#### Scenario: As-of date limits the cash aggregation
- **WHEN** the summary is requested with an explicit as_of timestamp
- **THEN** only DEPOSIT/WITHDRAWAL transactions with transacted_at on or before as_of are aggregated

### Requirement: Portfolio summary omits the short/long-term realized split
The portfolio summary response SHALL NOT include `total_realized_gain_short` or `total_realized_gain_long`. The total realized gain SHALL remain available as `total_realized_gain`, equal to the sum of all realized lot gains converted to the display currency, exactly as the former short + long sum.

#### Scenario: Summary response has no split fields
- **WHEN** `GET /portfolio/summary` is called for a portfolio with both short- and long-term sells
- **THEN** the response contains `total_realized_gain` but no `total_realized_gain_short`/`total_realized_gain_long` keys

#### Scenario: Total realized gain unchanged in value
- **WHEN** a portfolio realized +500 short-term and +1,500 long-term (EUR display)
- **THEN** `total_realized_gain` is 2,000, matching the previous short + long sum

### Requirement: Period metrics omit the short/long-term realized split
The period metrics attached to the summary (when a `period` is requested) SHALL NOT include `period_realized_gain_short` or `period_realized_gain_long`. `period_realized_gain` SHALL remain the diff of lifetime `total_realized_gain` between period start and now.

#### Scenario: Period response has no split fields
- **WHEN** `GET /portfolio/summary?period=1Y` is called
- **THEN** the response contains `period_realized_gain` but no `period_realized_gain_short`/`period_realized_gain_long` keys

### Requirement: Account API omits is_taxable
The account create, update, and response payloads SHALL NOT include `is_taxable`, and the `accounts.is_taxable` column SHALL be dropped by a new alembic migration.

#### Scenario: Account response has no is_taxable
- **WHEN** an account is created without any tax flag and then listed
- **THEN** the response contains no `is_taxable` key

#### Scenario: Migration drops the column
- **WHEN** the new alembic revision is applied
- **THEN** `accounts.is_taxable` no longer exists and downgrade restores it

### Requirement: Transaction API omits franking fields and the orphaned tax table is dropped
Transaction responses SHALL NOT include `franking_pct` or `franking_credit`; the `transactions.franking_pct`/`franking_credit` columns and the orphaned `tax_year_settings` table SHALL be dropped by the same new alembic migration.

#### Scenario: Transaction response has no franking keys
- **WHEN** a dividend transaction is listed via `GET /transactions/`
- **THEN** the response contains `tax_withheld` but no `franking_pct`/`franking_credit` keys

#### Scenario: Migration drops franking columns and tax_year_settings
- **WHEN** the new alembic revision is applied
- **THEN** the two transaction columns and the `tax_year_settings` table no longer exist, and downgrade restores them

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
