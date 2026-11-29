# Tasks

## 1. Data model: government-bond flag

- [ ] 1.1 Add `is_government_bond` (Boolean, default false) to `Asset` in `backend/shared/models.py` plus an Alembic revision adding the column with server default `false`; verify with `alembic upgrade head` + `alembic downgrade -1` round-trip on the dev DB.
- [ ] 1.2 Add a shared gov-bond name-marker helper (e.g. `is_government_bond_name(description)` in `backend/shared/assets.py`) matching BTP/BOT/CCT/CCTeu/BTP Italia/BTP Valore/BTP Più markers; verify with unit tests over the sample descriptions in `docs/intesa-sample/`.

## 2. Importers set the flag

- [ ] 2.1 In `backend/services/isp_trade_import.py`, set `is_government_bond` on the resolved Asset when the trade is a BOND matching the helper; verify with `backend/tests/test_isp_import.py` extended: BTP PDF sample → flag true, ETF sample → unchanged.
- [ ] 2.2 In `backend/services/isp_portfolio_import.py`, set `is_government_bond` when confirming a snapshot holding classified BOND; verify with a test feeding a patrimonio row with a "BTP …" description → flag true.

## 3. Italy tax engine

- [ ] 3.1 Create `backend/services/italy_tax_engine.py`: pure computation that replays `PortfolioEngine` FIFO lots up to a year-end and returns per-SELL gain rows (ISIN, class, gov flag, date, signed gain EUR, aliquota 12.5/26, imposta); verify with a new `backend/tests/test_italy_tax_engine.py` using fake DB sessions per repo convention (BTP +500 → 12.5%/62.50, ETF +200 → 26%/52.00, cross-year exclusion).
- [ ] 3.2 Add minusvalenze carry-forward: losses from years Y-1..Y-4 offset the year's gains chronologically, max 4 years; verify with tests (2023 loss −300 vs 2026 gain +1000 → 700 taxable; 2021 loss vs 2026 → expired).
- [ ] 3.3 Add dividend/interest aggregation (DIVIDEND/DISTRIBUTION at 26% with `tax_withheld`; INTEREST at 12.5% gov-bond / 26% other) and the year summary (totals per bucket, tax_due, tax_withheld, net_tax, losses_*); verify with engine tests including the empty-year case.

## 4. Tax router

- [ ] 4.1 Create `backend/routers/tax.py` mounted at `/api/v1/tax` in `backend/main.py`: `GET /tax/jurisdictions`, `GET /tax/it/summary|gains|dividends|interest|losses?year=`, `GET /tax/it/export?year=` (text/csv); auth-required, user-scoped, GET-only, year validated (422 outside 2000–2100); verify by exercising the endpoints with `httpx` against the test app (or router-level tests with fake DB): 200 shapes, 422 on `year=abc`, 405 on POST.

## 5. Frontend tax shell + Italy panel

- [ ] 5.1 Create `frontend/src/app/dashboard/tax/page.tsx` (year selector + jurisdiction tabs from `GET /tax/jurisdictions`, default tab = user's `tax_country` else IT, placeholder for unavailable jurisdictions) and add the Tax entry to `frontend/src/components/layout/Sidebar.tsx`; verify with `make type-check` (tsc --noEmit) green.
- [ ] 5.2 Create `frontend/src/lib/hooks/useTax.ts` (TanStack Query hooks for jurisdictions/summary/gains/dividends/interest/losses keyed by year) and `frontend/src/app/dashboard/tax/ItalyPanel.tsx` (summary cards + tabs + rows table with aliquota/imposta columns + CSV export button hitting `/tax/it/export`); verify with `make type-check` and a manual render of `/dashboard/tax` in dev.

## 6. Verification

- [ ] 6.1 Run `make test` (backend pytest suite) green including the new `test_italy_tax_engine.py` and extended ISP import tests.
- [ ] 6.2 Run `make type-check` green; run `openspec validate add-tax-page-italy-panel` clean.
