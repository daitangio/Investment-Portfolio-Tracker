# Tasks

## 1. Engine: collapse the ST/LT split to a single realized total

- [x] 1.1 In `backend/services/portfolio_engine.py`: replace `PortfolioState.realized_gain_short/long` and the unused `realized_gains_by_currency` with a single `realized_gain: Decimal = ZERO`; in `_apply_sell` drop the `holding_days >= 365` classification and accumulate `state.realized_gain += lot_gain`; remove `kind` from `RealizedFxEvent` and its construction site. Verify: `cd backend && ../.venv/bin/python -c "import services.portfolio_engine"` imports clean.
- [x] 1.2 In the summary assembly (`:798-860`): sum all `realized_fx_events` into one `realized_eur` (fallback `state.realized_gain`), drop `realized_short/long` display vars, set `PortfolioSummary.total_realized_gain=realized_display`; remove `total_realized_gain_short/long` from the `PortfolioSummary` dataclass and from `_serialize_summary`. Verify with a quick python snippet building a summary via the fake-DB style used in tests.
- [x] 1.3 Bump the summary cache key in `get_portfolio_summary` (e.g. `summary:v2:`) so old Redis entries with removed keys are never deserialized. Verify the key format change is present and `PortfolioSummary(**cached)` path is unreachable for v1 keys.

## 2. Router: strip API fields

- [x] 2.1 In `backend/routers/portfolio.py`: remove `total_realized_gain_short/long` and `period_realized_gain_short/long` from `PortfolioSummaryResponse` and their mappings in `_to_summary_response`; remove them from `PeriodMetrics` and compute `realized` in `_compute_period_metrics` as `current.total_realized_gain − start.total_realized_gain` (both the early-return and main return). Verify: `../.venv/bin/python -c "from routers.portfolio import PortfolioSummaryResponse; assert 'total_realized_gain_short' not in PortfolioSummaryResponse.model_fields"`.
- [x] 2.2 Remove `is_taxable` from `AccountCreate`, `AccountResponse`, `_to_account_response`, and the account update handler in `backend/routers/portfolio.py`. Verify the same model_fields assertion for `AccountResponse`.
- [x] 2.3 Remove `franking_pct`/`franking_credit` from the transaction response model and mapping in `backend/routers/transactions.py`. Verify: `../.venv/bin/python -c "from routers.transactions import TransactionResponse; assert 'franking_pct' not in TransactionResponse.model_fields"`.

## 3. Models, migration, seeds

- [x] 3.1 Remove `Account.is_taxable` (`backend/shared/models.py:53`) and `Transaction.franking_pct/franking_credit` (`:130-131`) from the ORM models. Verify models import clean.
- [x] 3.2 Add `backend/alembic/versions/20261128_03_strip_dead_tax_fields.py` with `down_revision = "20261128_02"` dropping columns `accounts.is_taxable`, `transactions.franking_pct`, `transactions.franking_credit` and table `tax_year_settings`, with a symmetric downgrade. Verify: `cd backend && ../.venv/bin/alembic history` shows the new revision on head (do NOT run `upgrade` — that needs explicit user authorization). Verify offline SQL generation: `../.venv/bin/alembic upgrade head --sql` (offline mode) renders the DROPs.
- [x] 3.3 Remove `is_taxable=False` from `backend/scripts/seed_dev_data.py:47` and `scripts/seed_dev_data.py:47`. Verify both files still parse (`python -m py_compile`).

## 4. Tests and verification

- [x] 4.1 Update `backend/tests/test_portfolio_currency.py:121,127` to assert on `total_realized_gain` (value = former short+long) instead of `total_realized_gain_long`; update `backend/tests/test_portfolio_cash_balance.py` `make_summary()` to drop the removed kwargs. Verify: `cd backend && ../.venv/bin/python -m pytest tests/test_portfolio_currency.py tests/test_portfolio_cash_balance.py -q`.
- [x] 4.2 Add absence assertions (response models have no removed fields) — added as `RemovedTaxFieldsAbsentTests` in `test_portfolio_cash_balance.py`. Verify same pytest run passes.
- [x] 4.3 Run the suite: `cd backend && ../.venv/bin/python -m pytest tests -q --ignore=tests/test_borsa_history.py --ignore=tests/test_btpfacile.py` (those two are pre-existing broken by archived fixtures) — expect all green. Verify `cd frontend && npx tsc --noEmit` still reports no errors.

## Workflow follow-up

- DONE 2026-11-28: user authorized and `alembic upgrade head` was run against the dev DB (localhost:15432/investment_platform): now at `20261128_03 (head)`; `accounts.is_taxable`, `transactions.franking_pct/franking_credit`, and table `tax_year_settings` confirmed gone via information_schema; 3 accounts / 34 transactions intact. Running containers still use the old image — `make rebuild` needed to pick up the new code.
- Archive the change with `/openspec-archive-change` after review and green tests.
