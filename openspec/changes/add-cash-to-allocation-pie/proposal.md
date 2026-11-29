# Proposal

## Why

The dashboard allocation pie (`AllocationPie` on the main dashboard) is built only from holdings grouped by asset class, with percentages relative to the sum of holdings' market values. Cash — tracked in the system as `DEPOSIT`/`WITHDRAWAL` transactions — never appears, so the pie misrepresents the true allocation of a portfolio that holds a meaningful cash balance (e.g. the "Liquidità" snapshot imported from Intesa Sanpaolo). Users cannot see what share of their net worth is sitting in cash.

## What Changes

- The `GET /portfolio/summary` response gains a `cash_balance` field: net of `DEPOSIT` minus `WITHDRAWAL` transactions for the selected accounts, expressed in the requested display currency.
- The dashboard allocation pie includes a `Cash` slice computed from `cash_balance`, with the pie denominator becoming holdings market value + cash balance (all asset-class slices re-normalize accordingly).
- The dashboard secondary metrics row replaces the "Tax Split" (ST/LT realized) card with a "Cash" card showing `cash_balance` in display currency.
- No other surfaces change: the "Total Net Worth" metric card, per-holding `weight_pct`, and `/portfolio/net-worth` remain holdings-only.

## Capabilities

### New Capabilities
- `dashboard-allocation`: Behavior of the dashboard allocation pie — composition of its slices, denominator, cash slice labeling, and empty/edge-case rendering.

### Modified Capabilities
- `portfolio-valuation`: The portfolio summary response gains a `cash_balance` field computed from deposit/withdrawal cash transactions in display currency.

## Impact

- Backend: `backend/routers/portfolio.py` (`PortfolioSummaryResponse`, `get_portfolio_summary`) — new `cash_balance` field; small SQL aggregation over `transactions` (type IN DEPOSIT/WITHDRAWAL, asset_id IS NULL) using `net_amount_eur`, converted to display currency at the current rate.
- Frontend: `frontend/src/lib/hooks/usePortfolio.ts` (`PortfolioSummary` type gains optional `cash_balance`), `frontend/src/app/dashboard/page.tsx` (denominator + `Cash` slice). `AllocationPie.tsx` itself needs no change.
- Tests: backend tests for the new summary field; no live DB required (existing fake-session test style).
