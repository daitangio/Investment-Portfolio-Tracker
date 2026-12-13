# Proposal

## Why

Exchange-traded commodities/notes (ETC/ETN) such as INVESCO PHYSICAL GOLD are currently classified as `ETF` by the Intesa Sanpaolo importers (the patrimonio sheet's "Totale ETF/ETC/ETN" section and the "IT ETFP" execution venue both map to ETF), so the dashboard allocation pie lumps them into the ETF slice. Gold/commodity exposure is economically different from fund exposure and should be visible as its own slice.

## What Changes

- Introduce `ETC` as a first-class `asset_class` value on `Asset` (persisted, alongside EQUITY/CRYPTO/ETF/MUTUAL_FUND/BOND/CASH).
- Detect ETC/ETN at import time via shared name/description heuristics (e.g. "ETC", "ETN", "PHYSICAL" keywords and known ETC product lines) in both the Intesa patrimonio snapshot importer and the Intesa trade-confirmation importer; anything on the ETFPlus venue that matches is classified `ETC` instead of `ETF`.
- Add a one-off backfill script (following the `backend/scripts/repair_etf_tickers.py` pattern) that reclassifies existing ETF assets matching the ETC heuristics to `ETC`.
- Treat `ETC` exactly like `ETF` for market-data pricing (Borsa Italiana ETFPlus ISIN pages, Yahoo ticker resolution, daily closes) so live pricing keeps working.
- Dashboard allocation pie renders `ETC` holdings as a slice labeled `ETC/ETN` (label mapping in the frontend); the analytics `by_asset_class` allocation gets the same key automatically since both group by `asset_class`.
- Manual override stays possible: the trading endpoints already accept a free-form `asset_class` when creating an asset, so a user can reclassify any asset to/from `ETC`.
- Italian tax engine is unaffected: only BOND + government-bond flag gets the 12.5% rate; ETC gains/dividends stay at the standard 26%.

## Capabilities

### New Capabilities

(none — this extends existing capabilities)

### Modified Capabilities

- `dashboard-allocation`: the pie SHALL render a slice labeled `ETC/ETN` for holdings whose `asset_class` is `ETC`, with percentages computed against the same denominator as other slices.
- `holdings-import`: Intesa patrimonio import SHALL classify ETC/ETN rows (section "ETF/ETC/ETN") as `ETC` when the row description matches the ETC heuristics, instead of blanket `ETF`.
- `trade-import`: Intesa trade-confirmation import SHALL classify ETFPlus-venue trades as `ETC` when the description matches the ETC heuristics, instead of blanket `ETF`.
- `etf-market-data`: ETC assets SHALL be priced and resolved exactly like ETF assets (ETFPlus ISIN pages, ticker resolution, daily closes, no ÷100 normalization).

## Impact

- Backend: `shared/assets.py` (new `detect_etc` heuristic helper + asset_class doc comment), `services/isp_portfolio_import.py`, `services/isp_trade_import.py`, `services/market_data_service.py` (treat `ETC` like `ETF`), `backend/scripts/repair_etc_assets.py` (new backfill), `shared/models.py` (comment only), tests for the importers and pricing.
- Frontend: `app/dashboard/page.tsx` (label map `ETC` → `ETC/ETN` for the pie/legend), `components/portfolio/HoldingsTable.tsx` and `app/dashboard/markets/page.tsx` (badge/tab label for `ETC`). The `AllocationPie` component itself needs no change.
- No API contract changes; `asset_class` is already a free-form string end to end.
- No database migration required (`asset_class` is a string column); backfill is a data script.
