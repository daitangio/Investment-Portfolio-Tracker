# Spec Delta

## Purpose

Defines how bond coupon payments (cedole) are represented as `INTEREST` transactions so the Italy tax engine (`italy-tax`) can tax them — 12.5% when the linked asset is a government bond (`assets.is_government_bond = true`), 26% otherwise. This spec covers the data contract and import invariants only; the concrete source format (Intesa PDF, statement, manual entry) is intentionally not specified yet.

## ADDED Requirements

### Requirement: Coupons are INTEREST transactions linked to the bond
A coupon payment SHALL be represented as a Transaction with `transaction_type = "INTEREST"`, `asset_id` set to the bond Asset, `quantity = NULL`, `price_per_unit = NULL`, `gross_amount`/`net_amount` equal to the coupon gross/net in the transaction currency, and `transacted_at` equal to the coupon payment date (or ex/value date when the payment date is unknown).

#### Scenario: BTP coupon represented
- **WHEN** a BTP pays a 120 EUR gross coupon on 2026-06-01
- **THEN** an INTEREST transaction exists with the BTP's asset_id, net_amount 120, currency EUR, transacted_at 2026-06-01

### Requirement: Coupons are FX-enriched to EUR like any transaction
Each coupon Transaction SHALL carry `fx_rate_to_eur`, `net_amount_eur`, and (when applicable) `price_per_unit_eur` frozen at the coupon date, using the same `enrich_transaction_with_eur` path as trades. EUR-denominated coupons SHALL use rate 1.0.

#### Scenario: EUR coupon needs no FX lookup
- **WHEN** an INTEREST transaction in EUR is created
- **THEN** `fx_rate_to_eur = 1.0` and `net_amount_eur = net_amount`

### Requirement: Coupons are deduplicated
Each imported coupon SHALL have a stable `import_hash` derived from (source, asset ISIN, coupon date, gross amount) so re-importing the same coupon source does not create duplicates.

#### Scenario: Re-import does not duplicate
- **WHEN** the same coupon source is imported twice
- **THEN** the second import reports the coupon as a duplicate and no new Transaction row is created

### Requirement: Tax classification by government-bond flag
`GET /api/v1/tax/it/interest?year=YYYY` SHALL tax each INTEREST row at 12.5% when its asset has `is_government_bond = true`, otherwise at 26%, and the year summary's `interest` / `interest_tax` SHALL aggregate these amounts.

#### Scenario: Corporate bond coupon at 26%
- **WHEN** an INTEREST transaction of 80 EUR is linked to a corporate bond asset in 2026
- **THEN** the interest row reports aliquota 26% and imposta 20.80 EUR

### Requirement: Withholding on coupons is captured, not double-counted
When the source document reports the bank's withheld tax on a coupon (ritenuta), it SHALL be stored in `transactions.tax_withheld` (not folded into `fees`), so `summary.tax_withheld` reflects it and `net_tax = tax_due − tax_withheld` does not double-count. The gross coupon SHALL remain in `net_amount`.

#### Scenario: Coupon with ritenuta
- **WHEN** a 120 EUR gross gov-bond coupon has 15 EUR withheld by the bank
- **THEN** the INTEREST transaction has net_amount 120, tax_withheld 15, and the 2026 summary shows interest_tax 15.00 and tax_withheld including 15

### Requirement: Source formats are pluggable (not yet specified)
The coupon import SHALL be structured so a new source parser (Intesa PDF, CSV statement, manual form) can produce INTEREST candidates conforming to the above invariants without changing the tax engine. No specific parser is required by this spec.

#### Scenario: Manual INTEREST entry is valid
- **WHEN** a user manually creates an INTEREST transaction for a bond coupon with a date, amount, and currency
- **THEN** it appears in `/tax/it/interest?year=` for its year with the correct aliquota
