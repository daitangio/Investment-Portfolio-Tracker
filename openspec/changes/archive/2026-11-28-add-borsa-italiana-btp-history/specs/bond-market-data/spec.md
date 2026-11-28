# Spec Delta

## ADDED Requirements

### Requirement: Borsa Italiana chart API is the primary historical source for BOND assets
The system SHALL fetch historical daily OHLCV prices for BOND/ISIN symbols from Borsa Italiana's per-instrument chart API (`grafici.borsaitaliana.it/api/instruments/{ISIN},XMIL,ISIN/history/period`) BEFORE trying Polygon or Yahoo Finance. Yahoo/Polygon SHALL remain in the chain for BOND symbols only as a fallback when the Borsa Italiana history request fails or returns no rows in the requested range.

#### Scenario: BTP history comes from Borsa Italiana
- **WHEN** historical daily prices are requested for BOND asset IT0005622128 over a 6-month range and the Borsa Italiana chart API returns daily candles
- **THEN** the returned rows are the Borsa Italiana candles, normalized to EUR per EUR of nominal (÷100), and Yahoo/Polygon are not queried

#### Scenario: Yahoo only as fallback for bonds
- **WHEN** historical prices are requested for a BOND ISIN and the Borsa Italiana chart API is unreachable (HTTP error, WAF block, timeout, unparseable response)
- **THEN** the system falls back to the btpfacile.it embedded series (see add-btpfacile-btp-fallback) and, if that also yields nothing, to the existing Polygon → Yahoo chain, which may still return empty

#### Scenario: Equities and ETFs are unaffected
- **WHEN** historical prices are requested for a non-BOND symbol (equity or ETF ISIN)
- **THEN** the provider chain is unchanged (Polygon → Yahoo, or the Borsa ETF path where it already applies) and the Borsa bond history API is not queried

### Requirement: Dual-ISIN alias resolution applies to Borsa Italiana history lookups
The system SHALL resolve placement ISINs to their market ISIN via the same alias map used for spot prices before querying the Borsa Italiana chart API, and returned rows SHALL be attributed to the original (placement) ISIN asset.

#### Scenario: Placement ISIN history via market ISIN
- **WHEN** historical prices are requested for placement ISIN IT0005713539 and the chart API serves market ISIN IT0005713547
- **THEN** the history for IT0005713547 is returned for the IT0005713539 asset

### Requirement: Borsa Italiana historical rows are normalized and date-filtered
The system SHALL return Borsa Italiana historical rows in the standard `{date, open, high, low, close, volume}` shape with `date` as `YYYY-MM-DD` (UTC), OHLC values divided by 100 like every other bond source (raw quotes are % of nominal), and only rows whose date falls within the requested [start, end] range SHALL be returned. Rows with a missing/invalid close SHALL be dropped.

#### Scenario: Normalized, in-range rows
- **WHEN** the chart API returns raw closes around 99.5 for a range and the request asks for a sub-range
- **THEN** returned closes are ~0.995, dates are `YYYY-MM-DD` strings within the requested range, and no out-of-range rows are included

### Requirement: Borsa Italiana history failures are tolerated like other providers
The system SHALL treat any Borsa Italiana chart-API error (non-200 status, WAF/JWT rejection, timeout, connection error, malformed JSON, missing candle fields) as "no history from this provider" and continue down the fallback chain (btpfacile embedded series, then Polygon → Yahoo, then the empty result) without raising. The existing Redis cache for historical prices SHALL apply to the final result regardless of which provider produced it.

#### Scenario: WAF block still returns a usable result or empty, never an exception
- **WHEN** grafici.borsaitaliana.it rejects the request (e.g. 403 from the WAF) for a BOND ISIN
- **THEN** the fallback chain runs unchanged and `get_historical_prices` returns either fallback rows or an empty list, without raising to the caller
