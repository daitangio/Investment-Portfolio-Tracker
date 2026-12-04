# Design

## Context

Today `Asset.asset_class` has no ETC/ETN value. The Intesa patrimonio snapshot importer maps the "Totale ETF/ETC/ETN" section to `ETF` (`services/isp_portfolio_import.py:_section_asset_class`), and the Intesa trade importer maps the "IT ETFP ETF" venue to `ETF` (`services/isp_trade_import.py`). The dashboard pie (`frontend/src/app/dashboard/page.tsx`) and the analytics allocation (`services/analytics_engine.py:_compute_allocation`) both group holdings by `asset_class`, so a persisted `ETC` class automatically becomes its own slice everywhere — the pie component itself needs no change, only a display label. See proposal.md for motivation.

## Goals / Non-Goals

**Goals:**
- `ETC` becomes a valid persisted `asset_class`, detected at import time and via a one-off backfill, overridable manually.
- ETC assets keep live pricing (ETFPlus ISIN pages, ticker resolution, daily closes) with no ÷100 normalization.
- Dashboard pie shows an `ETC/ETN`-labeled slice; analytics `by_asset_class` gets the same key.

**Non-Goals:**
- No new database migration — `asset_class` is already a free-form string column; the backfill is a data script.
- No tax changes — the Italy tax engine only special-cases BOND + government-bond flag (12.5%); ETC stays at the standard 26%.
- No change to Yahoo search classification (`routers/trading.py` maps quoteType ETF → ETF); ETC detection happens on the Intesa side and via manual override, not from Yahoo quote types (Yahoo reports most ETCs as ETF anyway).
- No changes to `AllocationPie.tsx` — it renders arbitrary keys already.

## Decisions

**D1 — Persisted `ETC` asset class instead of a display-time split.** The pie, the analytics endpoint, the holdings table and the markets page all consume `asset_class`; persisting the class keeps one source of truth and makes the slice appear everywhere for free. Alternative (frontend-only name-heuristic split of the ETF slice) was rejected: it would leave `/api/v1/analytics/allocation`, the holdings table and the markets page lumping ETC into ETF, and would duplicate the heuristic list.

**D2 — Shared heuristic helper in `shared/assets.py`.** A single `is_etc_description(name)` (word-boundary `ETC`/`ETN` tokens, plus physically-backed product markers such as `PHYSICAL`) used by both Intesa importers and the backfill script, so classification never drifts between snapshot import, trade import and backfill. Alternative (per-importer inline regexes) was rejected: three copies of the same list will diverge.

**D3 — ETC detected on top of the ETFPlus venue/section, not instead of it.** In both importers the ETC check runs only after the row/venue is known to be an ETF-family instrument (ETF/ETC/ETN section or "ETFP" venue); an MTA equity whose name happens to contain "ETC" must not be reclassified. Exchange for ETC stays `ETFPLUS` (that is where ETCs trade on Borsa Italiana), so `exchange_for_asset_class` maps ETC → ETFPLUS alongside ETF.

**D4 — Pricing: add `ETC` to the existing ETF branches, don't fork the code.** Concretely: `market_data_service.py:294` `asset_class in ("ETF", None)` → `("ETF", "ETC", None)`; the daily refresh query in `workers/tasks/market_data_tasks.py:51` `in_(("BOND", "ETF"))` → `("BOND", "ETF", "ETC")`. The ÷100 bond normalization already keys off `BOND` only, so ETC prices stay per-unit automatically.

**D5 — Label `ETC/ETN` applied in the frontend, class value stays `ETC`.** The stored value is the short class `ETC`; the pie/legend label mapping (`ETC` → `ETC/ETN`) lives next to the pie in `dashboard/page.tsx` (and the holdings-table badge in `HoldingsTable.tsx`), consistent with the existing `CRYPTO` → `Crypto` label there. The analytics API keeps returning the raw `ETC` key.

**D6 — Backfill as a script, following `backend/scripts/repair_etf_tickers.py`.** New `backend/scripts/repair_etc_assets.py` that flips ETF assets whose name matches `is_etc_description` to `ETC`. Not an Alembic data migration, matching the repo's existing repair-script convention; rerunnable and idempotent.

**D7 — Manual override via the existing free-form `asset_class`.** `routers/trading.py` already accepts any string; only the frontend `AssetClass` union type (`lib/hooks/useTrading.ts:8`) needs `"ETC"` added so the type system allows it.

## Risks / Trade-offs

- [Heuristic misclassification — an ETF whose name contains "ETC"/"PHYSICAL" gets classed ETC] → keyword list is conservative (standalone word-boundary tokens + "PHYSICAL"), only applies within the ETF/ETC/ETN section or ETFPlus venue, and any mistake is manually overridable per asset.
- [Existing assets stay ETF until the backfill runs] → documented in the migration plan; backfill is a one-time script run before deploy verification.
- [Yahoo search still returns quoteType "ETF" for ETCs] → accepted; detection relies on Intesa descriptions (which name the product, e.g. "INVESCO PHYSICAL GOLD") and manual override, not on provider quote types.
- [New class leaks into UI spots that switch on asset_class] → audit list: dashboard pie label, `HoldingsTable.tsx` market label, markets page tabs/badges, `AssetClass` type — all covered by tasks.

## Migration Plan

1. Deploy backend + frontend changes (additive; old `ETF` rows render exactly as before).
2. Run `backend/scripts/repair_etc_assets.py` once against the database to reclassify existing ETC assets (e.g. Invesco Physical Gold) to `ETC`.
3. Verify the dashboard pie shows the `ETC/ETN` slice and the holding still has a live price (ETFPlus path).
4. Rollback: rerun the script in reverse (set matching `ETC` rows back to `ETF`) or just reclassify manually; no schema change to undo.

## Open Questions

- Exact keyword list for `is_etc_description` beyond `ETC`/`ETN`/`PHYSICAL` (e.g. issuer-specific lines like "Xtrackers II Physical") — can be tuned later without changing specs; start with the conservative set.
