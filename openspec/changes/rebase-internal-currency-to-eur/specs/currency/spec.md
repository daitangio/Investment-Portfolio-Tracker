# Spec Delta

## MODIFIED Requirements

### Requirement: Backend FX Service EUR Support
The system SHALL use EUR as the internal pivot currency for all FX conversions in the FXService: rates are fetched as foreign -> EUR, and non-EUR pairs are computed as cross rates through EUR. The fallback source for EUR pairs SHALL be ECB euro foreign-exchange reference rates; RBA is no longer used.

#### Scenario: EUR to AUD conversion
- **WHEN** requesting FX rate from EUR to AUD
- **THEN** FXService returns valid rate (via Yahoo Finance EURAUD=X or ECB reference rates)

#### Scenario: AUD to EUR conversion
- **WHEN** requesting FX rate from AUD to EUR
- **THEN** FXService returns valid rate

#### Scenario: EUR to USD cross-rate
- **WHEN** requesting FX rate from EUR to USD
- **THEN** FXService returns valid rate (direct pair via Yahoo Finance EURUSD=X or ECB reference rates)

### Requirement: Portfolio Engine EUR Conversion
The system SHALL compute portfolio values in EUR as the internal reporting base and convert to the requested display currency from EUR at the edge.

#### Scenario: Portfolio converts to EUR
- **WHEN** requesting portfolio with display_currency="EUR"
- **THEN** PortfolioEngine returns values already in the EUR base without a further conversion step

#### Scenario: EUR portfolio values accurate
- **WHEN** viewing EUR-denominated portfolio
- **THEN** values match expected EUR amounts with correct formatting

### Requirement: EUR Test Coverage
The system SHALL include comprehensive test coverage for EUR currency support and the EUR pivot.

#### Scenario: EUR FX rates tested
- **WHEN** running _FakeFXService tests
- **THEN** conversion rates are consistent (X->EUR * EUR->X = 1)

#### Scenario: EUR portfolio conversion tested
- **WHEN** running portfolio currency tests
- **THEN** every supported display currency conversion from the EUR base passes

#### Scenario: EUR portfolio values verified
- **WHEN** testing portfolio display in any currency
- **THEN** cross-check validates: EUR base value * (EUR->display rate) = display value

## ADDED Requirements

### Requirement: Non-EUR cross rates via EUR pivot
The system SHALL compute FX rates for pairs where neither side is EUR by crossing through the EUR pivot: rate(A->B) = rate(A->EUR) / rate(B->EUR).

#### Scenario: AUD to USD computed through EUR
- **WHEN** requesting FX rate from AUD to USD
- **THEN** FXService returns the cross-rate (AUD->EUR) / (USD->EUR)

### Requirement: Default display currency is EUR
The system SHALL default to EUR as the display currency when no user preference is stored.

#### Scenario: Fresh visitor sees EUR
- **WHEN** a user with no stored display preference loads the dashboard
- **THEN** portfolio values display in EUR

#### Scenario: Stored preferences remain valid
- **WHEN** a user has a stored display preference of "AUD" or "USD" from before the rebase
- **THEN** the preference is honored and values display in that currency
