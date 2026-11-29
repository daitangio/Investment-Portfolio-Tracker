# Spec Delta

## ADDED Requirements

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
