# etf-market-data Specification

## Purpose

Prices European ETFs held by ISIN via Borsa Italiana's ISIN-keyed ETFPlus pages, with venue-aware ISIN-to-ticker resolution and Yahoo-ticker-driven history, so EUR holdings integrate correctly with the FX and portfolio engines.

## Requirements

### Requirement: ETF spot price by ISIN from Borsa Italiana ETFPlus
When a spot price is requested for an ETF asset whose symbol is an ISIN, the system SHALL first try the Borsa Italiana ETFPlus scheda page keyed by that ISIN, and only fall back to ticker-based providers when that page yields no price. ETF prices SHALL be used as-is in EUR — the percent-of-nominal (÷100) normalization SHALL NOT be applied to ETF assets.

#### Scenario: ETFPlus ISIN priced in EUR without normalization
- **WHEN** a spot price is requested for ETF asset LU1900066033 whose ETFPlus last-trade quote is 81.39
- **THEN** the returned price is 81.39 EUR, not 0.8139 and not the Swiss-listing quote

#### Scenario: Borsa page unavailable falls back to the resolved ticker
- **WHEN** borsaitaliana.it is unreachable and the asset has a stored ticker (e.g. CHIP.MI)
- **THEN** the system falls back to the ticker-based provider chain and still returns the EUR price rather than failing

#### Scenario: Non-ISIN ETFs are unaffected
- **WHEN** a spot price is requested for an ETF asset keyed by a plain ticker (e.g. an ASX or US ETF)
- **THEN** the Borsa Italiana path is skipped entirely and pricing behaves exactly as before this change

### Requirement: Venue-aware ISIN-to-ticker resolution
When resolving an ISIN-keyed ETF to a provider ticker, the system SHALL prefer the Italian-market listing quoted in the asset's currency, and SHALL NOT persist a ticker whose provider-reported currency disagrees with the asset's currency. A repair run SHALL backfill existing ETF/ISIN assets that have no stored ticker using this rule.

#### Scenario: Italian listing preferred over first search hit
- **WHEN** ISIN LU1900066033 resolves to the Yahoo ticker and both a Swiss (CHIP.SW) and an Italian (CHIP.MI) listing exist
- **THEN** the stored ticker is the Italian listing CHIP.MI

#### Scenario: Currency mismatch is rejected
- **WHEN** the only candidate ticker's provider metadata reports a currency different from the asset currency
- **THEN** that ticker is not stored and no live ticker is persisted (the asset keeps falling back to Borsa ISIN pricing)

#### Scenario: Existing broken rows are repaired
- **WHEN** the backfill repair runs and ETF assets with ISIN symbols have no stored ticker (e.g. LU1900066033, IE00B1YZSC51)
- **THEN** their stored tickers are populated with the venue-aware resolution result

### Requirement: Historical prices for ISIN-keyed ETFs
The system SHALL fetch historical prices, chart candles, and prices at a specific past date for ISIN-keyed ETF assets using their resolved ticker, in the asset's currency, exactly as spot pricing already does.

#### Scenario: Chart history uses the resolved ticker
- **WHEN** daily chart history is requested for ETF asset LU1900066033 with stored ticker CHIP.MI
- **THEN** the history comes from CHIP.MI in EUR (e.g. ~253 daily closes per year), not from the raw ISIN

#### Scenario: Price at a past date works
- **WHEN** a portfolio or analytics calculation requests the closing price of LU1900066033 on a past trading day
- **THEN** a price is returned via the resolved ticker instead of an empty result

#### Scenario: Unresolvable ETF degrades gracefully
- **WHEN** an ISIN-keyed ETF has no stored ticker and no Borsa ETFPlus page exists
- **THEN** history requests return empty and the portfolio still values the holding from stored Price rows without error

### Requirement: Daily ETF official-close history rows
The system SHALL refresh ISIN-keyed ETF assets once per day at low priority, appending one Price row per asset per day from the Borsa Italiana official close in EUR, without modifying previously stored rows.

#### Scenario: Task appends daily history
- **WHEN** the daily refresh task runs for ETF asset LU1900066033 with a live official close
- **THEN** a new EUR Price row is appended for that date and previous rows are untouched

#### Scenario: Provider down leaves history intact
- **WHEN** the daily refresh runs while borsaitaliana.it is unreachable
- **THEN** existing Price rows are unchanged and no partial row is written

### Requirement: Regression — ETFPlus holdings valued live
The system SHALL value the ETFPLUS ETF holdings LU1900066033 and IE00B1YZSC51 with a fresh EUR spot price from Borsa Italiana (falling back to the resolved Yahoo ticker), converted to the reporting currency through the FX service, so prices no longer stall at the import-time snapshot.

#### Scenario: Portfolio shows a live ETF price
- **WHEN** the portfolio summary is computed after this change with the backfill applied
- **THEN** LU1900066033 shows a live EUR spot price (e.g. ~81.39) instead of the stale stored Price row, and market value converts to the reporting currency via the FX service

### Requirement: Quoted "N.A." cells never yield a price
The system SHALL parse a labeled quote field (ETFPlus "Closing Price", bond "Official Close") only from the table cell that belongs to its own row. A cell whose content is not a number — including "N.A." shown while the market is open — SHALL yield no price, never a value scanned from another cell, and the daily refresh SHALL then append no Price row for that asset.

#### Scenario: Mid-session ETF scheda yields no closing price
- **WHEN** the ETF scheda page for IE00B1YZSC51 shows last trade 39.27 and "Closing Price" = "N.A." during market hours
- **THEN** the closing-price parse returns None (not 19.00), and the daily refresh appends no row for that asset

#### Scenario: Post-close ETF scheda still quotes the real closing price
- **WHEN** the ETF scheda page for IE00B1YZSC51 shows "Closing Price" = 38.91 after the session close
- **THEN** the parsed closing price is 38.91 EUR per share

#### Scenario: Bond official close stays cell-bounded
- **WHEN** a bond scheda page renders the "Official Close" value cell as "N.A." or empty
- **THEN** the official close parse returns None instead of a numeric value from a later cell

#### Scenario: Valuation fallback never sees garbage closes
- **WHEN** an ETF has no live price and its newest stored Price row predates a refresh run that hit an N.A. scheda
- **THEN** stored-price fallback uses the older correct row, because the N.A. run appended nothing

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
