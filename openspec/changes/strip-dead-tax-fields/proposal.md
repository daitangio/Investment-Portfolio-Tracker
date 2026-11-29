# Proposal

## Why

The ATO tax engine (`ato_tax_engine.py`) and `/tax/ato/*` endpoints were deleted earlier, and the dashboard's Tax Split card was just replaced by a Cash card. That left a trail of dead tax metadata that is stored, serialized, and exposed over the API but never read by any logic: the ST/LT realized-gain split in the portfolio engine and summary response, `Account.is_taxable`, `Transaction.franking_pct/franking_credit`, and the orphaned `tax_year_settings` table. Keeping it costs maintenance and misleads readers into thinking tax reporting exists. The project mantra is "less is more" — remove it.

## What Changes

- **Backend engine** (`services/portfolio_engine.py`): drop the short/long split — `PortfolioState.realized_gain_short/long` and the already-unused `realized_gains_by_currency`, the `kind` field on `RealizedFxEvent`, the `>= 365 days` classification in `_apply_sell`, `PortfolioSummary.total_realized_gain_short/long`, and the split keys in `_serialize_summary`. `total_realized_gain` stays, computed as the single sum of realized lot gains (FX-converted as today).
- **Backend API** (`routers/portfolio.py`): remove `total_realized_gain_short/long` and `period_realized_gain_short/long` from `PortfolioSummaryResponse`; `PeriodMetrics`/`_compute_period_metrics` compute period realized from the `total_realized_gain` diff only. Remove `is_taxable` from `AccountCreate`/`AccountResponse`/update mapping. Remove `franking_pct/franking_credit` from the transaction response in `routers/transactions.py`.
- **Models + migration** (`shared/models.py`, new alembic revision): drop columns `accounts.is_taxable`, `transactions.franking_pct`, `transactions.franking_credit`, and drop the orphaned `tax_year_settings` table. Old migration files are NOT edited — a new down-migration is added on top of the current head (`20261128_02`).
- **Seed scripts**: remove `is_taxable=False` from `backend/scripts/seed_dev_data.py` and `scripts/seed_dev_data.py`.
- **Tests**: update `test_portfolio_currency.py` (asserts on `total_realized_gain_long`) and `test_portfolio_cash_balance.py`; add assertions that removed fields are absent.
- **Frontend**: already clean — the unused type fields were removed with the Tax Split card change; this change only verifies `tsc` stays green.
- **Cache compat**: engine Redis cache entries serialized with the old keys must not break `PortfolioSummary(**cached)` — bump the cache key version.

**BREAKING**: `/api/v1/portfolio/summary` response loses four fields; account create/update lose `is_taxable`; transaction responses lose franking fields. No in-repo consumer uses them (verified by grep); external consumers would need to ignore the missing fields.

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `portfolio-valuation`: the portfolio summary response and the account/transaction API surface lose the dead tax-split/tax-metadata fields described above (delta spec under `specs/portfolio-valuation/spec.md`).

## Impact

- `backend/services/portfolio_engine.py`, `backend/routers/portfolio.py`, `backend/routers/transactions.py`, `backend/shared/models.py`, new file `backend/alembic/versions/<date>_01_strip_dead_tax_fields.py`, both seed scripts, `backend/tests/test_portfolio_currency.py`, `backend/tests/test_portfolio_cash_balance.py`.
- Frontend: no code change (type fields already removed); `tsc --noEmit` verification only.
- Deploy: apply the new alembic migration (drops columns/table — destructive on DBs that have them; dev-only data expected). API breaking change as noted.
