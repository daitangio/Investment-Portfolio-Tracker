# Proposal

## Why

The app's internal canonical currency is AUD: every FX conversion pivots through AUD and every transaction freezes its AUD value at transaction date — a design justified by ATO (Australian) tax compliance. This portfolio is now EUR-centric (Intesa Sanpaolo imports, BTP bonds, Borsa Italiana pricing) and reports for tax purposes to Italy, so the AUD pivot is a needless detour that adds cross-rate noise, an RBA dependency, and a dead AU tax engine. The internal base should be EUR.

## What Changes

- **FX pivot flips to EUR**: FXService fetches all rates as `X -> EUR` and computes cross rates via the EUR pivot. The RBA fallback (RBA_SERIES_ID, rba_fx_api_url) is removed and replaced by ECB euro foreign-exchange reference rates.
- **BREAKING — Transaction frozen columns rebased**: `fx_rate_to_aud`, `net_amount_aud`, `price_per_unit_aud` become `fx_rate_to_eur`, `net_amount_eur`, `price_per_unit_eur`. A one-time deterministic backfill computes EUR values from already-frozen AUD values (`eur = native x fx_rate_to_aud / EURAUD at txn date`), then drops the AUD columns. New transactions freeze EUR at transaction date (same invariant, rebased).
- **Engines compute in EUR base**: portfolio, analytics, dividend, and all import services use EUR as the internal reporting base; `display_currency` is converted from EUR at the edge. Default display currency becomes EUR.
- **Legacy binary-era columns dropped**: `net_amount_usd` and its dead twin `fx_rate_to_usd` (never set beyond default 1.0, zero code references), together with their never-firing fallback branches. The orphaned `TaxLot` model and empty `tax_lots` table (US wash-sale machinery, only user is the deleted `tax_engine.py`) are removed as well.
- **BREAKING — AU tax layer deleted**: `ato_tax_engine.py`, `tax_engine.py`, `routers/tax.py` and its `main.py` wiring, the `TaxYearSettings` model, and their tests are removed; `/api/v1/tax/*` endpoints cease to exist. The frontend already no longer calls them.
- **Config de-AU'd**: `default_currency="EUR"`; `cgt_discount_rate`, `tax_year_start_month/day`, `default_tax_jurisdiction`, `rba_fx_api_url` removed from Settings.
- **Frontend**: display-currency default becomes EUR; the display set stays {EUR, USD, AUD}.
- **Non-goal**: Italian tax reporting (calendar-year, 26% capital-gains regime, IVAFE) is a separate future change. Display-currency set membership is unchanged.

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

- `currency`: the pivot requirement flips from AUD to EUR — FXService cross rates and portfolio conversion go via the EUR pivot, the FX fallback becomes ECB reference rates, and the default display currency becomes EUR.
- `portfolio-valuation`: the reporting base becomes EUR — frozen historical rates are stored as `fx_rate_to_eur`, and the market-value round-trip runs through EUR instead of AUD; ATO references are dropped.
- `trade-import`: FX enrichment at execution date populates `fx_rate_to_eur`, `net_amount_eur`, `price_per_unit_eur` instead of the AUD columns; ATO references in the capability purpose are dropped.

## Impact

- **Backend services**: `fx_service.py` (pivot + ECB fallback + `enrich_transaction_with_eur`), `portfolio_engine.py`, `analytics_engine.py`, `dividend_service.py`, `transaction_import.py`, `isp_trade_import.py`, `isp_portfolio_import.py`, `bank_import_service.py`, `trading_analysis_service.py`, `sync_service.py`, `ai_advisor_service.py` (~102 hardcoded `"AUD"` literals).
- **Routers**: `transactions.py`, `portfolio.py`, `analytics.py` defaults; `tax.py` deleted.
- **DB**: Alembic migration renaming the three Transaction columns + backfill; the legacy `net_amount_usd` column and the `TaxYearSettings` table are dropped.
- **External deps**: RBA API dropped; ECB reference-rate source added (exact endpoint decided in design).
- **Tests**: ~17 backend test files reference AUD; `test_ato_tax_engine.py` deleted with the engine.
- **Frontend**: `lib/context/CurrencyContext.tsx` default EUR; no type-member changes.
