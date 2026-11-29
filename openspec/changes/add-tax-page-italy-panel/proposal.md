# Proposal

## Why

The app was rebased to an EUR internal base and the old AU/ATO tax layer was deleted (change `2026-11-28-rebase-internal-currency-to-eur`), so there is currently no tax reporting at all. Users holding assets through Intesa Sanpaolo (regime amministrato) need a per-calendar-year view of Italian tax exposure — plusvalenze with the 12.5% / 26% split, bank-withheld ritenute, dividends, bond interest, and minusvalenze carry-forward — computed from the trades and snapshots already imported.

## What Changes

- **Tax page shell** at `/dashboard/tax`: calendar-year selector plus jurisdiction tabs; the Italy panel is implemented, other jurisdictions render a placeholder. `User.tax_country` (existing column, set to `"IT"`) selects the default panel. Sidebar gains a Tax entry.
- **Backend tax router** `routers/tax.py` mounted at `/api/v1/tax` with a jurisdiction-generic surface: `GET /tax/jurisdictions`, and per-jurisdiction endpoints `GET /tax/it/summary|gains|dividends|interest|losses?year=YYYY` plus `GET /tax/it/export?year=YYYY` (CSV). Backed by a new pure `services/italy_tax_engine.py` that replays the portfolio engine's FIFO lots per calendar year.
- **Tax rates**: capital gains, dividends, and interest on Italian government bonds (BTP/BOT/CCT/…) are taxed at **12.5%**; corporate bonds, equities, ETFs, crypto at **26%**. Realized losses (minusvalenze) carry forward up to 4 calendar years and offset same-nature gains. Tax year is the calendar year.
- **`assets.is_government_bond` boolean** (new column via Alembic migration, default `false`): the explicit flag that drives the 12.5% bucket. Set at import time by the Intesa Sanpaolo trade-PDF and patrimonio importers using bond-name heuristics (BTP/BOT/CCT/…).
- **Coupons**: `INTEREST` transactions are classified by the Italy tax engine (12.5% gov bond / 26% other), but importing coupons from Intesa documents is a **separate change** (`add-tax-coupon-import`), not in this scope.

## Capabilities

### New Capabilities

- `tax-page`: generic Tax page shell — jurisdiction tabs, calendar-year selector, panel routing, sidebar entry — designed so additional jurisdictions can be added as panels without restructuring.
- `italy-tax`: Italian regime amministrato tax computation and API — per-calendar-year summary, per-row gains with aliquota, dividends, interest, minusvalenze carry-forward (4 years), CSV export, driven by `assets.is_government_bond`.

### Modified Capabilities

- `trade-import`: Intesa Sanpaolo trade-PDF import SHALL set `assets.is_government_bond` when the imported bond is an Italian government bond.
- `holdings-import`: Intesa Sanpaolo patrimonio snapshot import SHALL set `assets.is_government_bond` when the holding is an Italian government bond.

## Impact

- Backend: new `backend/routers/tax.py`, new `backend/services/italy_tax_engine.py`, wiring in `backend/main.py`, `assets.is_government_bond` column in `backend/shared/models.py` + new Alembic revision, flag-setting in `backend/services/isp_trade_import.py` and `backend/services/isp_portfolio_import.py`, new tests.
- Frontend: new `frontend/src/app/dashboard/tax/` (page shell + `ItalyPanel.tsx`), new `frontend/src/lib/hooks/useTax.ts`, Sidebar entry in `frontend/src/components/layout/Sidebar.tsx`.
- No existing API contracts change (purely additive endpoints/column); the new column is nullable-safe with default `false`.
