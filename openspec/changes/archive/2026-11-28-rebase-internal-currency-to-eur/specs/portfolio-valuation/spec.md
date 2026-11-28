# Spec Delta

## MODIFIED Requirements

### Requirement: Cost basis displayed in lot currency when it matches display currency
The system SHALL compute cost basis in the display currency directly from the lot's original currency when the two match (e.g. EUR asset displayed in EUR), without routing through the EUR pivot. This prevents FX-rate drift between the historical acquisition rate and the current rate from distorting the displayed cost basis. When display and lot currencies differ, cost basis SHALL use the frozen historical rate between them at the acquisition date.

#### Scenario: EUR bond cost basis shown in EUR
- **WHEN** a holding of 3000 EUR nominal of IT0005735201 was bought at 100% (cost 3000 EUR, no fees) and the display currency is EUR
- **THEN** the displayed total_cost_basis is exactly 3000.00 EUR, not 3000 × fx_hist / fx_current (e.g. 2907.60)

#### Scenario: AUD display still uses historical FX for ATO compliance
- **WHEN** the same EUR holding is displayed in AUD
- **THEN** the cost basis in AUD uses the historical EUR→AUD rate at the acquisition date (e.g. 3000 × 1.65 = 4950 AUD), consistent with the frozen historical FX rate stored per transaction

### Requirement: Market value uses current FX for both legs
The system SHALL compute market value by converting the current price from the asset's quote currency to EUR at the current rate, then to the display currency at the current rate, so the round-trip cancels and market value equals quantity × price in the asset's currency when display matches.

#### Scenario: Market value unaffected by FX drift
- **WHEN** a holding of 3000 EUR nominal is priced at 1.017 EUR per EUR nominal and displayed in EUR
- **THEN** market_value is 3051 EUR regardless of the EUR→AUD exchange rate
