# Proposal

## Why

The Portfolio Value chart collapses to the listing date of the most recently listed holding. Because `_build_portfolio_series` (backend/services/analytics_engine.py) computes a daily sum in which a holding with no price on a day contributes `NaN`, and `ffill()` cannot fill dates before a symbol's first available price, one late-listed instrument (e.g. a BTP Valore issued in late October) truncates the entire portfolio series — every period of 3M or more returns the same ~6-week window, so switching periods appears to do nothing.

## What Changes

- `_build_portfolio_series` SHALL extend each holding's price series backward to the requested period start before the weighted sum, so a holding listed after the period start no longer truncates the portfolio series.
- Holdings with no price history at all (provider failures, unknown ISINs) SHALL be excluded from the weighted sum with their weight re-distributed across the remaining holdings, instead of silently shrinking the series or distorting weights.
- The portfolio series for any requested period SHALL cover the full requested range (subject to the existing earliest-transaction cap), regardless of individual holdings' listing dates.

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

- `portfolio-valuation`: add a requirement governing the portfolio value-history series when holdings lack price data for part of the requested range (late listing or missing history), replacing the current implicit behavior where the earliest first-price date across holdings defines the series start.

## Impact

- `backend/services/analytics_engine.py` — `_build_portfolio_series` (backfill of pre-listing prices, weight normalization for holdings without history).
- `backend/routers/analytics.py` — no API shape change; the `/portfolio-value-history` payload stays identical.
- Frontend — none: `PortfolioValueChart` already renders whatever range the API returns.
- Tests — new backend tests for the series builder covering late-listed and history-less holdings.
