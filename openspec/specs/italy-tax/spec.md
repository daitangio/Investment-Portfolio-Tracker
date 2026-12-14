# italy-tax Specification

## Purpose
Computes Italian tax exposure under regime amministrato (administered savings, where the broker calculates and withholds tax at source) for a given calendar year, from the transactions already imported (Intesa Sanpaolo trades and snapshots, manual entries). Exposes a per-jurisdiction API at `/api/v1/tax/it/*` and feeds the Italy panel of the tax page. Tax year is the calendar year (1 Jan – 31 Dec). All amounts are in EUR (the internal base).

## Requirements

### Requirement: Jurisdiction registry
`GET /api/v1/tax/jurisdictions` SHALL return the list of known jurisdictions with `code`, `label`, and `available` fields. Italy (`{code: "IT", label: "Italy", available: true}`) SHALL always be present.

#### Scenario: Registry contains Italy
- **WHEN** `GET /api/v1/tax/jurisdictions` is called
- **THEN** the response includes `{code: "IT", label: "Italy", available: true}`

### Requirement: Government-bond flag drives the 12.5% rate
The system SHALL classify an asset as Italian government bond when `assets.is_government_bond` is true. Realized gains, bond interest, and (for completeness) any income on such assets SHALL be taxed at **12.5%**; all other assets (corporate BOND, EQUITY, ETF, CRYPTO, and BOND with `is_government_bond=false`) SHALL be taxed at **26%**. Dividends on equities/ETFs SHALL be taxed at 26%.

#### Scenario: BTP gain taxed at 12.5%
- **WHEN** a SELL realizes a gain of 1,000 EUR on an asset with `asset_class="BOND"` and `is_government_bond=true`
- **THEN** the gain row reports aliquota 12.5% and imposta 125.00 EUR

#### Scenario: ETF gain taxed at 26%
- **WHEN** a SELL realizes a gain of 1,000 EUR on an ETF asset
- **THEN** the gain row reports aliquota 26% and imposta 260.00 EUR

### Requirement: Calendar-year realized gains via FIFO
`GET /api/v1/tax/it/gains?year=YYYY` SHALL replay the portfolio engine's FIFO lot matching and return one row per SELL transaction executed in the given calendar year, with: asset ISIN/symbol, asset class, government-bond flag, transaction date, realized gain in EUR, aliquota (12.5% or 26% per the flag), and imposta (gain × aliquota). Gains and losses SHALL be signed (a lot sold below cost contributes a negative row).

#### Scenario: Two sells in the year, one gov bond one ETF
- **WHEN** in 2026 the user sold a BTP (`is_government_bond=true`) with realized gain +500 EUR and an ETF with realized gain +200 EUR
- **THEN** `GET /api/v1/tax/it/gains?year=2026` returns 2 rows: 500 EUR at 12.5% (62.50 EUR) and 200 EUR at 26% (52.00 EUR)

#### Scenario: Sell in another year is excluded
- **WHEN** a SELL was executed on 2025-11-03
- **THEN** `GET /api/v1/tax/it/gains?year=2026` does not include it, and `?year=2025` does

### Requirement: Minusvalenze carry-forward up to 4 years
`GET /api/v1/tax/it/losses?year=YYYY` SHALL return total losses realized in the year, losses used to offset that year's gains, and the residual carry-forward (with originating year). Losses from the 4 preceding calendar years SHALL offset gains of any asset class, oldest first; a loss SHALL NOT carry forward more than 4 years.

#### Scenario: Loss from 3 years ago offsets current gain
- **WHEN** a -300 EUR loss was realized in 2023 and a +1,000 EUR gain in 2026
- **THEN** `?year=2026` reports 300 EUR of carry-forward used, taxable gain 700 EUR, and residual carry-forward 0

#### Scenario: Loss older than 4 years expires
- **WHEN** a -300 EUR loss was realized in 2021 and the requested year is 2026
- **THEN** the 2021 loss does not appear in `?year=2026` losses or carry-forward

### Requirement: Summary aggregates the year
`GET /api/v1/tax/it/summary?year=YYYY` SHALL return per-year totals: `total_gain` (signed realized gains after carry-forward offset), `gain_gov_125` / `gain_other_26` (offset gain portions per rate bucket), `tax_due`, `dividends` / `dividends_tax`, `interest` / `interest_tax`, `tax_withheld` (sum of `transactions.tax_withheld` in the year), `losses_realized` / `losses_used` / `losses_carryforward`, and `net_tax` = `tax_due − tax_withheld` (reported signed).

#### Scenario: Summary for a year with one gov-bond sell
- **WHEN** 2026 contains a single BTP sell with +500 EUR gain and the bank withheld 62.50 EUR (`tax_withheld`)
- **THEN** the summary reports `total_gain=500`, `gain_gov_125=500`, `tax_due=62.50`, `tax_withheld=62.50`, `net_tax=0`

### Requirement: Dividends and interest endpoints
`GET /api/v1/tax/it/dividends?year=YYYY` SHALL return one row per DIVIDEND/DISTRIBUTION transaction in the year (gross EUR, `tax_withheld`, net, 26% imposta) and `GET /api/v1/tax/it/interest?year=YYYY` SHALL return one row per INTEREST transaction (gross EUR, aliquota 12.5% when the linked asset is a government bond else 26%, imposta). Both endpoints SHALL work even when no such transactions exist (empty list).

#### Scenario: Government-bond coupon taxed at 12.5%
- **WHEN** an INTEREST transaction of 120 EUR is linked to a BTP asset in 2026
- **THEN** `?year=2026` interest rows show aliquota 12.5% and imposta 15.00 EUR

#### Scenario: Empty year returns empty lists
- **WHEN** no DIVIDEND or INTEREST transactions exist in 2025
- **THEN** both endpoints return empty lists with HTTP 200

### Requirement: CSV export
`GET /api/v1/tax/it/export?year=YYYY` SHALL return a `text/csv` download with one section per income type (gains, dividends, interest, losses) containing the same rows as the JSON endpoints, with EUR amounts formatted with 2 decimals.

#### Scenario: Export contains all sections
- **WHEN** `GET /api/v1/tax/it/export?year=2026` is called for a year with gains and dividends
- **THEN** the CSV body contains `GAINS`, `DIVIDENDS`, `INTEREST`, `LOSSES` section headers and rows matching the JSON endpoints

### Requirement: All endpoints are read-only and scoped to the user
Every `/api/v1/tax/it/*` endpoint SHALL require authentication, SHALL consider only the authenticated user's transactions, SHALL be read-only (GET only; writes SHALL return 405), and SHALL reject a non-integer or out-of-range `year` (e.g. before 2000 or after 2100) with HTTP 422.

#### Scenario: Other user's transactions are invisible
- **WHEN** user B calls `GET /api/v1/tax/it/summary?year=2026`
- **THEN** only user B's transactions contribute to the summary

#### Scenario: Invalid year rejected
- **WHEN** `GET /api/v1/tax/it/summary?year=abc` is called
- **THEN** the response is HTTP 422
