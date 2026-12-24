# Bond Market Data Specification

## Purpose

Lets the market data layer price fixed-income assets — specifically Italian government bonds held via Intesa Sanpaolo — by ISIN using Borsa Italiana MOT pages and fallback providers (Yahoo, Polygon), with consistent %→per-EUR-of-nominal normalization across ALL sources, a quoted-price field for display, stored-price fallback, and daily refresh.

## Requirements

### Requirement: Consistent normalization across all price sources for BOND assets
The system SHALL return bond prices in EUR-per-EUR-of-nominal (raw MOT % quote ÷ 100) from EVERY price source: Borsa Italiana spot, Borsa Italiana official close, Yahoo Finance fallback, and Polygon fallback. When a fallback provider returns a raw price ≥ 10 for a BOND/ISIN symbol (indicating a % of nominal quote rather than a per-EUR price), the system SHALL divide it by 100.

#### Scenario: Borsa Italiana spot returns normalized price
- **WHEN** a spot price is requested for BOND asset IT0005735201 whose MOT last-trade quote is 101.70
- **THEN** the returned price is 1.017 (EUR per EUR of nominal)

#### Scenario: Yahoo fallback also returns normalized price
- **WHEN** Borsa Italiana is unreachable and the spot price for BOND asset IT0005735201 falls back to Yahoo Finance, which returns 101.70
- **THEN** the returned price is 1.017 (divided by 100), NOT 101.70

#### Scenario: Market value is correct regardless of source
- **WHEN** a holding of 3000 EUR nominal of IT0005735201 is valued at the normalized price 1.017
- **THEN** the market value is 3051 EUR (3000 × 1.017), not 305100

### Requirement: BOND prices displayed as % of nominal in the UI
The system SHALL display the bond price as the raw market quote (% of nominal, e.g. 101.70) in the frontend, derived from the normalized `last_price` (EUR per EUR of nominal) by multiplying by 100 when `asset_class == "BOND"`. The API only exposes `last_price`; the ×100 display conversion happens in the frontend.

#### Scenario: Bond price shown as 101.70 not 1.02
- **WHEN** the portfolio summary includes BOND asset IT0005735201 with normalized last_price 1.017
- **THEN** the UI Price column shows 101.70 (1.017 × 100) for that row

#### Scenario: Non-bond holdings show last_price directly
- **WHEN** the portfolio summary includes a non-BOND asset (e.g. ETF) with last_price 39.64
- **THEN** the UI Price column shows 39.64 (no ×100)

### Requirement: Historical prices and charts normalized for BOND assets
The system SHALL apply the same ÷100 normalization to historical OHLCV prices fetched from Yahoo/Polygon for BOND/ISIN symbols, so period return calculations and charts use consistent per-EUR prices.

#### Scenario: Period return uses normalized prices
- **WHEN** the period price return is computed for BOND asset IT0005735201 using Yahoo historical data where raw closes are ~101.70
- **THEN** the return is computed from normalized closes (~1.017), giving the correct percentage (e.g. +1.70%), not a 100× distorted value

### Requirement: Regression — IT0005735201 valued correctly
The system SHALL value IT0005735201 (3000 EUR nominal, cost basis 100% = 3000 EUR) at a MOT quote of 101.70 as: last_price 1.017 (displayed as 101.70 in the UI), market_value 3051 EUR, unrealized_gain_pct ≈ +1.70%.

#### Scenario: Full holding snapshot for IT0005735201
- **WHEN** the portfolio summary is computed for a holding of 3000 EUR nominal of IT0005735201 at MOT quote 101.70 with cost basis 3000 EUR
- **THEN** last_price ≈ 1.017 (UI shows 101.70), market_value ≈ 3051 EUR, unrealized_gain ≈ +51 EUR, unrealized_gain_pct ≈ +1.70%

### Requirement: Borsa Italiana spot price for BOND assets
The system SHALL fetch the spot price of a BOND asset from Borsa Italiana's per-ISIN MOT scheda page (`borsaitaliana.it/borsa/obbligazioni/mot/{type}/scheda/{ISIN}-MOTX.html`), where {type} is derived from the asset name (BTP, BOT, CCT, ...), parsing the server-rendered last-trade price and falling back to the official close.

#### Scenario: Sample BTP priced
- **WHEN** a spot price is requested for BOND asset IT0005622128
- **THEN** the returned price is approximately 0.995 (EUR per EUR of nominal, from MOT quote 99.529 ÷ 100)

### Requirement: MOT prices normalized to EUR per EUR of nominal
The system SHALL divide Borsa Italiana MOT quotes (which are % of nominal, e.g. 99.529) by 100, so that quantity (nominal EUR) × price = market value in EUR, consistent with import-time Price rows and cost basis.

#### Scenario: BTP market value is correct
- **WHEN** the spot price for IT0005622128 (last trade 99.529) is fetched while holding 10.000 EUR nominal
- **THEN** the price is 0.99529 and the computed market value is ≈ 9.952,90 EUR — not 995.290

### Requirement: Price caching and failure tolerance
The system SHALL cache price responses in Redis like other providers, retry transient failures, and on total failure return the newest stored Price row for the asset rather than null when one exists.

#### Scenario: Site down still values the holding
- **WHEN** borsaitaliana.it is unreachable but a Price row exists for the ISIN
- **THEN** get_price returns the stored price and its date instead of failing the portfolio view

### Requirement: Snapshot market price stored as Price row
The system SHALL write each holding's Prezzo Mercato from the patrimonio file into the Price table (asset_id, EUR, as-of date) at import time, so the portfolio is valued even when live pricing is unavailable.

#### Scenario: Import stores prices
- **WHEN** the sample file is imported
- **THEN** Price rows exist (one per holding) in EUR dated at the as-of date, with bond prices already normalized (÷100)

### Requirement: Daily bond price refresh
The system SHALL provide a low-priority background task that refreshes BOND asset prices once a day from Borsa Italiana official closes and appends normalized Price rows for history and charts.

#### Scenario: Task appends history
- **WHEN** the daily refresh task runs for a BOND asset with a live price
- **THEN** a new Price row is appended for that date (normalized ÷100) and previous rows are untouched

### Requirement: Dual-ISIN retail bonds priced through their market ISIN
The system SHALL resolve custodied placement ISINs of dual-ISIN Italian retail bonds to their quoted market ISIN before fetching Borsa Italiana MOT quotes (live spot and daily official close). Assets, transactions, portfolio keys and Price rows SHALL remain keyed on the placement ISIN held in custody; only the quote lookup is routed through the market ISIN. Bonds not present in the alias map SHALL be quoted by their own ISIN unchanged.

#### Scenario: BTP Italia Sì valued at the live market quote
- **WHEN** a spot price is requested for placement ISIN IT0005713539 (market ISIN IT0005713547, MOT last quote 100.30)
- **THEN** the quote is fetched from the market ISIN's scheda page and the returned price is 1.003 (EUR per EUR of nominal)

#### Scenario: BTP Più valued at the live market quote
- **WHEN** a spot price is requested for placement ISIN IT0005634792 (market ISIN IT0005634800, MOT last quote 95.56)
- **THEN** the returned price is 0.9556, and the stored/fallback Price row still belongs to the IT0005634792 asset

#### Scenario: Daily refresh stores rows for the placement ISIN
- **WHEN** the daily bond price refresh runs for placement ISIN IT0005696320 (market ISIN IT0005696338, official close 96.07884)
- **THEN** a normalized Price row (0.9607884, source BORSA_ITALIANA) is appended for the IT0005696320 asset

#### Scenario: Non-aliased bonds are unaffected
- **WHEN** a spot price is requested for IT0005622128, which is not in the alias map
- **THEN** the scheda page is fetched for IT0005622128 itself, as before

### Requirement: Official close date parsed from the scheda close-date cell
The system SHALL parse the "Official Close Date" printed on Borsa Italiana MOT scheda pages as YY/MM/DD (e.g. `26/11/20` = 2026-11-20), validating the result is a plausible recent close date; if the YY/MM/DD reading is not plausible the system SHALL fall back to DD/MM/YY, and if the cell cannot be parsed the close date SHALL be treated as unknown. Daily refresh rows SHALL use the parsed date so one row exists per close date.

#### Scenario: Short-form close date reads as YY/MM/DD
- **WHEN** the scheda close-date cell shows `26/11/20` (Friday 20 Nov 2026) with close 99.56285
- **THEN** the parsed close date is 2026-11-20 — not 2020-11-26

#### Scenario: Implausible YY/MM/DD reading falls back to DD/MM/YY
- **WHEN** the close-date cell reads `26/11/2026` (4-digit year, so a YY/MM/DD reading of year 2611 is impossible)
- **THEN** the date is parsed as DD/MM/YYYY 2026-11-26 if plausible, otherwise treated as unknown

#### Scenario: Daily refresh deduplicates on the correct date
- **WHEN** the daily refresh runs twice for the same close date
- **THEN** only one BORSA_ITALIANA Price row exists for that asset and date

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

### Requirement: btpfacile.it fallback for BOND spot prices when Borsa Italiana fails
The system SHALL try btpfacile.it (`btpfacile.it/it/btp/{ISIN}`) as a price source for BOND assets when every Borsa Italiana MOT segment lookup has failed (HTTP error, 429 too-many-requests, timeout, or unparseable page), before falling back to Yahoo/Polygon. The quote parsed from the btpfacile page is a % of nominal and SHALL be divided by 100 exactly like a MOT quote, returning EUR per EUR of nominal.

#### Scenario: Borsa Italiana 429 falls back to btpfacile
- **WHEN** a spot price is requested for BOND asset IT0005622128, all borsaitaliana.it MOT segment requests return HTTP 429, and btpfacile.it shows a quote of 99,58 for that ISIN
- **THEN** the returned price is 0.9958 (EUR per EUR of nominal)

#### Scenario: Borsa Italiana 404/unparseable also falls back
- **WHEN** a spot price is requested for a BOND ISIN whose MOT scheda pages are unreachable or unparseable and btpfacile.it has the ISIN
- **THEN** the btpfacile quote (÷100) is returned instead of falling straight to Yahoo

#### Scenario: btpfacile 404 falls through to Yahoo/Polygon
- **WHEN** a spot price is requested for a non-BTP bond (e.g. a BOT/CCT ISIN with no btpfacile page, HTTP 404) and Borsa Italiana also failed
- **THEN** the btpfacile step returns no price and the existing Yahoo/Polygon fallback chain runs unchanged

#### Scenario: Borsa Italiana success never touches btpfacile
- **WHEN** a spot price is requested for a BOND ISIN and Borsa Italiana returns a valid last-trade price
- **THEN** the btpfacile.it site is not requested and the Borsa price is returned

### Requirement: Dual-ISIN alias resolution applies to btpfacile lookups
The system SHALL resolve placement ISINs to their market ISIN via the same alias map used for Borsa Italiana before querying btpfacile.it, and the returned price SHALL be attributed to the original (placement) ISIN asset.

#### Scenario: Placement ISIN priced through btpfacile via market ISIN
- **WHEN** a spot price is requested for placement ISIN IT0005713539, Borsa Italiana fails, and btpfacile.it quotes market ISIN IT0005713547 at 100,30
- **THEN** the price fetched from the IT0005713547 page is returned as 1.003 for the IT0005713539 asset

### Requirement: btpfacile.it fallback for the daily official-close refresh
The system SHALL use btpfacile.it as a fallback source for the daily BOND price refresh when Borsa Italiana official closes are unavailable, parsing the quote and the "ultima quotazione" timestamp from the per-ISIN page, and SHALL store the result as a Price row with source `BTPFACILE` (normalized ÷100, dated by the parsed quote timestamp when plausible, else the run date). One row per asset per date per source SHALL exist.

#### Scenario: Daily refresh stores a BTPFACILE row when Borsa is down
- **WHEN** the daily bond refresh runs for a BOND asset, Borsa Italiana is unreachable, and btpfacile.it shows quote 99,58 with ultima quotazione 2026-11-26 17:35 for that ISIN
- **THEN** a Price row (0.9958, source BTPFACILE, price_type CLOSE, dated 2026-11-26) is appended for the asset, and no duplicate BTPFACILE row is added if the task runs again for the same date

#### Scenario: BTPFACILE and BORSA_ITALIANA rows coexist
- **WHEN** a Price row already exists for an asset and date with source BORSA_ITALIANA and the refresh later succeeds via btpfacile for the same date
- **THEN** both rows may exist (the unique constraint is per source) and the newest stored row remains the total-failure fallback

### Requirement: btpfacile.it failures are tolerated like other providers
The system SHALL treat any btpfacile.it error (non-200 status, timeout, connection error, unparseable HTML, missing price) as "no price from this provider" and continue down the fallback chain (Yahoo/Polygon, then stored Price row) without raising.

#### Scenario: btpfacile unreachable still values the holding
- **WHEN** both borsaitaliana.it and btpfacile.it are unreachable for a BOND asset but a stored Price row exists
- **THEN** get_price returns no live price and the portfolio view falls back to the stored Price row as before, without erroring

### Requirement: btpfacile.it embedded chart as fallback historical series for BTPs
The system SHALL parse the daily quote chart embedded in the btpfacile.it per-ISIN page (Chart.js `labels` / `datasets[0].data`) and expose it as a historical daily series for BOND assets, tried AFTER the Borsa Italiana chart API (see `add-borsa-italiana-btp-history`) and BEFORE Yahoo/Polygon in the history chain, with the quote divided by 100 exactly like a MOT quote.

#### Scenario: BTP history falls back to the embedded btpfacile chart
- **WHEN** historical prices are requested for BOND asset IT0005622128 over the last month, the Borsa Italiana chart API fails, and the btpfacile page embeds daily quotes around '99.78' with labels ending at the current quote date
- **THEN** the returned rows are the embedded series with closes ≈ 0.9978 (÷100), dates as `YYYY-MM-DD` within the requested range, and Yahoo/Polygon are not needed

### Requirement: btpfacile history rows use the standard shape and requested range
Returned btpfacile history rows SHALL use the standard `{date, open, high, low, close, volume}` shape with `date` as `YYYY-MM-DD`, OHLC equal to the quote (quote-only series, volume 0), and only rows within the requested [start, end] range.

#### Scenario: Row shape and normalization
- **WHEN** the btpfacile embedded series is returned for a BTP
- **THEN** each row has `date` as `YYYY-MM-DD`, open = high = low = close = quote ÷ 100, and volume 0

#### Scenario: Longer ranges get only the available sub-range
- **WHEN** a 2-year history is requested for a BTP and only the btpfacile fallback is reachable
- **THEN** only the ~2-3 months of embedded chart rows within the requested range are returned (the rest of the range is absent), without error

#### Scenario: Unparseable chart falls through to Yahoo/Polygon
- **WHEN** the btpfacile page has no embedded chart or the labels cannot be dated plausibly
- **THEN** the btpfacile history step returns no rows and the Yahoo/Polygon fallback chain runs unchanged

### Requirement: btpfacile chart labels are dated by year inference
The chart labels (Italian `D mon` form, no year) SHALL be dated by inferring the year from the page's quote timestamp ("ultimo aggiornamento prezzo"), walking backwards from the last label and handling Dec→Jan rollover; label sequences whose inferred dates fall outside a ~1-year plausibility window SHALL be treated as unparseable.

#### Scenario: Year inferred from the quote timestamp
- **WHEN** the btpfacile page shows "ultimo aggiornamento prezzo" 24/11/2026 and the chart labels run from '29 lug' to '24 nov'
- **THEN** the labels are dated 2026-07-29 … 2026-11-24 (single-year series, all 2026)

#### Scenario: Dec→Jan rollover walks the year backwards
- **WHEN** the page quote timestamp is 10/01/2027 and the chart labels run from '28 dic' to '8 gen'
- **THEN** '28 dic' is dated 2026-12-28 and '8 gen' is dated 2027-01-08

### Requirement: Dual-ISIN alias resolution applies to btpfacile history lookups
The system SHALL resolve placement ISINs to their market ISIN via the same alias map before fetching the btpfacile page for history, exactly as for spot prices.

#### Scenario: Placement ISIN history via market ISIN page
- **WHEN** historical prices are requested for placement ISIN IT0005713539 and the btpfacile page for market ISIN IT0005713547 embeds a quote series
- **THEN** the series is returned for the IT0005713539 asset, ÷100-normalized

### Requirement: Bond page types are tried most likely first
When looking up a bond on Borsa Italiana, the system SHALL try the page type suggested by the asset name first, then the remaining types. It SHALL remember the type that worked for later requests.

#### Scenario: Name matches the page type
- **WHEN** an uncached price is requested for a bond named "BOT ZC SEP27"
- **THEN** the BOT page is requested first and no other page is requested if it has a price

#### Scenario: Abbreviated name points to the wrong type
- **WHEN** a bond named "BTPVAL 27OT31" has no page under the plain BTP type
- **THEN** the remaining types are tried and the price is found under BTP Valore

#### Scenario: Later request for the same bond
- **WHEN** the price of the same bond is requested again after its cached price expired
- **THEN** only the page type that worked before is requested
