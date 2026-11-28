# Design

## Context

All FX flows pivot through AUD (`services/fx_service.py`), Transactions freeze AUD values at txn date (`shared/models.py:158-160`), and engines compute in an AUD base (`portfolio_engine.py`, `analytics_engine.py`). ~102 hardcoded `"AUD"` literals across ~30 backend files, 17 test files. The AU tax layer (`ato_tax_engine.py`, `tax_engine.py`, `routers/tax.py` wired at `main.py:76`, `TaxYearSettings`) is unreferenced by the frontend. See proposal.md for motivation.

## Goals / Non-Goals

**Goals:**
- EUR becomes the single internal reporting base: FX pivot, frozen transaction values, engine computation.
- Existing frozen AUD data converts deterministically to EUR; AUD columns then disappear.
- The freeze-at-transaction-date invariant survives, rebased to EUR.

**Non-Goals:**
- Italian tax rules (26% CGT, calendar year, IVAFE) — future change.
- Configurable/reportable base currency — no second deployment exists to justify the abstraction.
- Changes to the display currency set ({EUR, USD, AUD}) or frontend formatting.

## Decisions

### D1: Hard flip, not a configurable base
Replace AUD literals with EUR throughout. Alternative: `report_base_currency` setting threaded through engines and frozen columns — rejected: doubles the diff, adds config plumbing, and frozen-value semantics (`net_amount_<base>`) get ambiguous for exactly one real deployment. "Less is more."

### D2: Column rebase via add → backfill → drop, with the network call OUT of the migration
Two Alembic migrations bracket a repo-convention backfill script:
1. Migration A: add `fx_rate_to_eur`, `net_amount_eur`, `price_per_unit_eur` (nullable), and drop `TaxYearSettings` plus the orphaned `TaxLot` model's empty `tax_lots` table (no remaining references once the tax layer is deleted).
2. `scripts/rebase_aud_to_eur.py` (dry-run default, `APPLY=1` to write — matches `repair_asx_assets.py` convention): fetches the EURAUD close for each unique transaction date once (via `_yahoo_range` batch, not per-row), then per row: `net_amount_eur = net_amount_aud / euraud`, `price_per_unit_eur = price_per_unit_aud / euraud`, `fx_rate_to_eur = fx_rate_to_aud / euraud` (rows with `currency='AUD'` are the degenerate case `fx_rate_to_aud=1`; EUR-native rows get `1.0` directly).
3. Migration B: drop the three `*_aud` columns and the legacy `net_amount_usd` + `fx_rate_to_usd` columns.
Deriving from stored AUD values (not re-fetching native→EUR per row) reuses only already-frozen data and keeps an exact inverse relationship with what's stored. Fresh databases (create_all) simply get the new schema; the script is a no-op.

### D3: ECB replaces RBA as the fallback rate source
Primary stays Yahoo (`EUR{X}=X` pairs, historical lookups, existing retry code). Fallback: ECB euro foreign-exchange reference rates (published natively as `1 EUR = X foreign`, ~30 currencies, daily) — official, no third-party proxy. ECB orientation matches the EUR pivot exactly where RBA's matched AUD. `RBA_SERIES_ID`, `_rba_rate`, and `rba_fx_api_url` are deleted.

### D4: Freeze invariant preserved, base letter changes
`enrich_transaction_with_aud` → `enrich_transaction_with_eur` (same signature/shape); engines keep consuming frozen historical rates + spot rates-to-base — the change is mechanical renames, not architectural. Redis cache keys `fx:{from}:{to}:{date}` are currency-agnostic: no flush needed, stale AUD-pivot entries age out via existing TTLs.

### D5: AU tax layer deleted outright
Delete `ato_tax_engine.py`, `tax_engine.py` (US-oriented, equally orphaned), `routers/tax.py` + `main.py` wiring, `TaxYearSettings` model, `test_ato_tax_engine.py`, and AU settings from `config.py` (`cgt_discount_rate`, `tax_year_start_month/day`, `default_tax_jurisdiction`). `/api/v1/tax/*` endpoints disappear (BREAKING; frontend already calls nothing there).

### D6: Frontend default only
`CurrencyContext` default becomes EUR; stored `display_currency` values (AUD/USD) remain honored (see currency delta). No type-member or formatting changes.

## Risks / Trade-offs

- [Backfill correctness] → deterministic formula from frozen values; script dry-run prints a sample diff plus a cross-check of N rows against direct native→EUR Yahoo closes before APPLY.
- [Yahoo rate-limits during backfill] → one batched `_yahoo_range` request per unique-date span, not per row; retry logic already in FXService.
- [Rounding drift vs "native" EUR quotes] → ≤ 1e-6 per rate (existing quantization); irrelevant for display and there is no external AUD consumer left to disagree with.
- [Forgotten AUD literals] → completion gate: `grep -rn "AUD" backend/ --include="*.py"` returns only intended display-currency references (display set still includes AUD) and zero pivot/base usages; full test suite green.
- [Dropping net_amount_usd] → verified NULL in all existing rows (live check: 0/33 transactions populate it); its only readers are never-firing fallback branches (portfolio_engine, routers/portfolio) that this change deletes, plus the tax engines it also deletes.
- [Dropping TaxYearSettings] → verified unreferenced after router/engine deletion; single self-hosted instance, DB backup taken before migration.

## Migration Plan

1. Take DB backup.
2. Deploy code + Migration A; run `scripts/rebase_aud_to_eur.py` (dry-run, review, `APPLY=1`).
3. Migration B (drop AUD columns).
4. Rollback: restore backup + `git revert` — no dual-write period (single self-hosted instance).
5. Archive-time touch-up: the main specs' non-requirement prose still references the old base (currency spec Constraint "AUD Pivot", portfolio-valuation Purpose "AUD as the ATO reporting base", trade-import Purpose "ATO CGT") — update those lines in `openspec/specs/` when archiving, since requirement deltas do not rewrite them. Also rename the portfolio-valuation scenario "AUD display still uses historical FX for ATO compliance" (kept for delta-matching; its content is already rebased) to drop the stale ATO framing.

## Open Questions

- Exact ECB endpoint (official SDW data API vs frankfurter.app proxy) — resolvable during the fallback-fetcher task without changing specs, approach, or task breakdown.
