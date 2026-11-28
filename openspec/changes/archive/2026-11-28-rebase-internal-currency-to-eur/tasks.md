# Tasks

## 1. Data model, migrations, backfill

- [x] 1.1 Rebase `Transaction` FX columns in `backend/shared/models.py`: `fx_rate_to_aud`→`fx_rate_to_eur`, `net_amount_aud`→`net_amount_eur`, `price_per_unit_aud`→`price_per_unit_eur`, and delete the legacy `net_amount_usd`/`fx_rate_to_usd` columns plus the `TaxYearSettings` and `TaxLot` models. Verify: `grep -rn "_aud\|net_amount_usd\|fx_rate_to_usd\|TaxLot\|TaxYearSettings" backend --include="*.py"` shows no model-attribute references outside the backfill script and migration history.
- [x] 1.2 Alembic Migration A: add the three `*_eur` columns (nullable Numeric, same precision) and drop `tax_year_settings` + `tax_lots`. Verify: `alembic upgrade head` on dev DB; all three columns exist, `tax_year_settings` and `tax_lots` are gone.
- [x] 1.3 Write `backend/scripts/rebase_aud_to_eur.py`: raw-SQL backfill (dry-run default, `APPLY=1` to write, matching repair-script convention) — batch-fetch EURAUD closes per unique transaction date via `_yahoo_range`, then `*_eur = *_aud / euraud` (EUR-native rows get rate 1.0). Verify: dry-run prints row count + sample diff and a cross-check of 10 rows against direct native→EUR Yahoo closes; `APPLY=1` run on dev DB leaves zero NULL `*_eur` where `*_aud` was populated.
- [x] 1.4 Alembic Migration B: drop the three `*_aud` columns and the legacy `net_amount_usd` + `fx_rate_to_usd` columns. Verify: `alembic upgrade head`; columns gone; `/api/v1/portfolio/summary` still responds.

## 2. FXService rebase

- [x] 2.1 Flip `backend/services/fx_service.py` to the EUR pivot: rename `get_aud_rate`/`convert_to_aud`/`enrich_transaction_with_aud` to their `_eur` equivalents, compute cross rates via EUR, delete `RBA_SERIES_ID`/`_rba_rate`/RBA fallback, add ECB reference-rate fallback for EUR pairs (ECB orientation is `1 EUR = X foreign`). Stablecoin normalization unchanged. Verify: updated unit tests for rate fetch (mocked httpx: Yahoo hit, ECB fallback, cross-rate math) pass.

## 3. Engines and services rebase

- [x] 3.1 Rebase `portfolio_engine.py`: defaults to EUR, lot/`RealizedFxEvent` fields to `fx_rate_to_eur`, FX request legs and spot rates to EUR, and delete the dead `net_amount_usd` fallback branches (`_apply_dividend`, income path). Verify: `test_portfolio_currency.py` (updated to EUR base) passes.
- [x] 3.2 Rebase `analytics_engine.py`: `display_currency` default EUR, `base_ccy` EUR, benchmark-currency logic (`.AX` → EUR via AUD leg). Verify: analytics engine tests pass.
- [x] 3.3 Rebase ingest paths: `transaction_import.py` (AUD broker profiles → EUR), `isp_trade_import.py`, `isp_portfolio_import.py`, `bank_import_service.py`, `dividend_service.py`, `routers/transactions.py` (enrichment call). Verify: `test_isp_trade_import.py`, `test_isp_import.py`, `test_bank_import*`, `test_transaction_import*` pass with EUR enrichment assertions.
- [x] 3.4 Sweep remaining services: `trading_analysis_service.py`, `sync_service.py`, `ai_advisor_service.py`, `news_service.py`, `shared/assets.py`, `routers/analytics.py`, `routers/portfolio.py` (remove the `net_amount_usd` fallback branch), `scripts/repair_asx_assets.py` (retire or re-point to EUR), `backend/scripts/seed_dev_data.py` (drop redundant `net_amount_usd` kwargs). Verify: completion gate — `grep -rn '"AUD"' backend --include='*.py' | grep -v tests` returns only display-currency references (display set still includes AUD), zero pivot/base usages.

## 4. AU tax layer deletion

- [x] 4.1 Delete `services/ato_tax_engine.py`, `services/tax_engine.py`, `routers/tax.py`, the `tax` import + `include_router` in `main.py`, the `TaxYearSettings` model, and `config.py` AU settings (`cgt_discount_rate`, `tax_year_start_month/day`, `default_tax_jurisdiction`, `rba_fx_api_url`). Verify: backend boots (`create_all` lifespan OK); `grep -rn "ato_tax\|TaxYearSettings\|/tax" backend` returns only migration history.
- [x] 4.2 Delete `tests/test_ato_tax_engine.py` and fix any remaining test imports of deleted modules. Verify: `make test` collects and runs the full suite.

## 5. Config and frontend defaults

- [x] 5.1 Set `config.py` `default_currency="EUR"`; set `frontend/lib/context/CurrencyContext.tsx` default to EUR while honoring stored `display_currency` values. Verify: `make type-check` clean; a fresh browser session (cleared localStorage) shows EUR.
- [x] 5.2 Frontend EUR sweep (added after 5.1 under-scoped the frontend): rebase IspImportPanel.tsx (*_eur API fields, drop AUD column/rate chip/CGT text), import/page.tsx (bank-import EUR columns + ECB copy), HoldingsTable.tsx (EUR drawer values), hooks (usePortfolio, useAnalytics EUR defaults + *_eur fields), PortfolioValueChart, TopBar, AuthContext, transactions/page.tsx manual-form fallbacks, formatters.ts (EUR default, delete formatAUD/AU financial-year helpers); delete the orphaned ATO Tax Center page + Sidebar link. Verify: tsc --noEmit clean; remaining AUD references are only display-set/native-currency uses.

## 6. End-to-end verification

- [x] 6.1 Full verification pass: `make test` green; `make type-check` clean; with `make infra` running, `GET /api/v1/portfolio/summary?display_currency=AUD` converts from the EUR base and `display_currency=EUR` shows native EUR values; `openspec validate rebase-internal-currency-to-eur --strict` OK.

## Workflow follow-up

- Archive the change via the openspec archive workflow once tasks are complete; while archiving, touch up non-requirement prose in `openspec/specs/` (currency spec "AUD Pivot" constraint, portfolio-valuation Purpose, trade-import Purpose) per design.md Migration Plan step 5.
- Append the session WIP entry to `LOG.md` per repo convention.
