# Spec Delta

## ADDED Requirements

### Requirement: ETC assets are priced exactly like ETF assets
The system SHALL treat every asset with asset_class "ETC" the same as an ETF for all market-data purposes: Borsa Italiana ETFPlus ISIN-keyed spot pricing first with ticker-provider fallback, venue-aware ISIN-to-ticker resolution, historical prices and chart candles via the resolved ticker, daily official-close Price rows, and no percent-of-nominal (÷100) price normalization.

#### Scenario: ETC spot price by ISIN from Borsa Italiana ETFPlus
- **WHEN** a spot price is requested for an ETC asset whose symbol is an ISIN (e.g. Invesco Physical Gold) whose ETFPlus last-trade quote is 95.12
- **THEN** the returned price is 95.12 EUR, not 0.9512 and not a foreign-listing quote

#### Scenario: ETC daily close refresh appends Price rows
- **WHEN** the daily refresh task runs for an ISIN-keyed ETC asset with a live official close
- **THEN** a new EUR Price row is appended for that date, exactly as for ETF assets

#### Scenario: ETC holding valued live in the portfolio
- **WHEN** the portfolio summary is computed for a holding with asset_class "ETC" after the ETC backfill
- **THEN** the holding shows a live EUR spot price from the ETFPlus/ticker chain, converted to the reporting currency via the FX service
