# Spec Delta

## ADDED Requirements

### Requirement: FX-enrich trades to EUR at execution date
The system SHALL populate fx_rate_to_eur, net_amount_eur, and price_per_unit_eur on each imported Transaction. For EUR-denominated trades the rate SHALL be 1.0; for non-EUR trades the rate SHALL be the native→EUR rate at the trade's execution date via FXService.

#### Scenario: Imported EUR trades carry EUR equivalents natively
- **WHEN** a PDF with EUR-denominated trades is imported
- **THEN** each persisted Transaction includes fx_rate_to_eur=1.0, net_amount_eur, and price_per_unit_eur equal to the native EUR values

#### Scenario: Non-EUR trades get historical EUR rates
- **WHEN** a trade in a non-EUR currency is imported
- **THEN** the Transaction stores the native→EUR rate at the execution date and the EUR-converted net_amount_eur and price_per_unit_eur

## REMOVED Requirements

### Requirement: FX-enrich trades to AUD at execution date
**Reason**: The internal reporting base becomes EUR; transactions freeze EUR values at execution date, not AUD.
**Migration**: A one-time backfill converts existing fx_rate_to_aud, net_amount_aud, and price_per_unit_aud into fx_rate_to_eur, net_amount_eur, and price_per_unit_eur (eur = native x fx_rate_to_aud / EURAUD at the transaction date); the AUD columns are then dropped.
