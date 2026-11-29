# Tasks

## 1. Backend: cash_balance in portfolio summary

- [x] 1.1 Add `cash_balance: float` to `PortfolioSummaryResponse` in `backend/routers/portfolio.py` and populate it in `_to_summary_response` (new optional param, default 0.0). Verify with `cd backend && ../.venv/bin/python -c "from routers.portfolio import PortfolioSummaryResponse; print(PortfolioSummaryResponse.model_fields['cash_balance'])"`.
- [x] 1.2 Add a `_cash_balance_eur(user_id, account_ids, as_of, db)` helper in `backend/routers/portfolio.py` that aggregates `Transaction` rows (`transaction_type IN ('DEPOSIT','WITHDRAWAL')`, `asset_id IS NULL`, scoped to user/accounts, `transacted_at <= as_of`), summing `coalesce(net_amount_eur, net_amount * fx_rate_to_eur, 0)` signed +DEPOSIT/−WITHDRAWAL. Verify the query compiles and runs against the fake-session style used in `backend/tests/`.
- [x] 1.3 Wire the helper into `get_portfolio_summary`: compute EUR cash, convert with the existing `_display_conversion_rate(display_ccy, as_of)` (skip when display is EUR), pass into `_to_summary_response`; also cover the empty-accounts early-return path with `cash_balance=0`. Verify by calling the endpoint function with a fake DB in a new test (see 1.4).
- [x] 1.4 Add `backend/tests/test_portfolio_cash_balance.py` (unittest + fake AsyncSession, matching existing test style) covering: deposits-only, deposits net of withdrawals, non-cash types excluded, account scoping, as_of cutoff, EUR vs non-EUR display conversion, negative net returned unclamped. Verify with `cd backend && ../.venv/bin/python -m pytest tests/test_portfolio_cash_balance.py -q`.

## 2. Frontend: Cash slice in the dashboard pie

- [x] 2.1 Add optional `cash_balance?: number` to the `PortfolioSummary` interface in `frontend/src/lib/hooks/usePortfolio.ts`. Verify with `cd frontend && npx tsc --noEmit`.
- [x] 2.2 In `frontend/src/app/dashboard/page.tsx`, compute `cash = max(portfolio?.cash_balance ?? 0, 0)`, set the pie denominator to `allocationTotal + cash`, re-normalize `allocationPctByAssetClass` against it, and add `Cash: cashPct` to the object passed to `<AllocationPie data={...} />` (only when `cashPct > 0`). Verify with `cd frontend && npx tsc --noEmit` and by rendering the dashboard with a stubbed summary containing cash_balance (e.g. via the existing storybook-less manual check or a quick component test) confirming the legend shows `Cash` with the right percentage.

- [x] 2.3 Replace the `Tax Split` MetricCard in `frontend/src/app/dashboard/page.tsx` with a `Cash` card (`formatCurrency(portfolio?.cash_balance ?? 0, false, ccy)`, subtitle "Net deposits (DEPOSIT − WITHDRAWAL)", Banknote icon); drop the now-unused `PieChart` import and `periodRealizedShort`/`periodRealizedLong` consts. Verify with `cd frontend && npx tsc --noEmit`.

## 3. Integration verification

- [x] 3.1 Run the full backend suite: `cd backend && ../.venv/bin/python -m pytest tests -q` — confirm no regressions in existing portfolio/import tests. (171 passed; test_borsa_history.py + 13 test_btpfacile.py failures are pre-existing: their fixture paths point at non-archived change dirs after commit 87d618e moved them to openspec/changes/archive/ — untouched by this change.)
- [x] 3.2 Run frontend type check `cd frontend && npx tsc --noEmit` and confirm the dashboard page still compiles with the new denominator logic. (No errors found.)
- [x] 3.3 Manually sanity-check the math: with holdings 80,000 and cash 20,000 the pie shows Cash 20.0% and asset slices normalized against 100,000; with cash_balance 0 the pie is identical to before. (Verified via node replica of the page math: 60/20/20 with cash; 75/25 unchanged with 0, negative, or missing cash.)

## Workflow follow-up

- Archive the change with `/openspec-archive-change` after review and after tasks 1–3 pass.
