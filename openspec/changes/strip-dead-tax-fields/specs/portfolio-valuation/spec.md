# Spec Delta

## ADDED Requirements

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
