# Design

## Context

The dashboard allocation pie is rendered by `AllocationPie` (a generic name→% donut) fed from `frontend/src/app/dashboard/page.tsx`, which currently groups `portfolio.holdings` by `asset_class` and divides by the holdings-only market-value total. The `/portfolio/summary` response (`backend/routers/portfolio.py`) has no cash field; cash exists only as `DEPOSIT`/`WITHDRAWAL` transactions with `asset_id = NULL` (written by the ISP import as the current "Liquidità" snapshot and by bank imports as cash movements). The router already has `_display_conversion_rate(display_currency, as_of)` returning the EUR→display rate, and the engine converts everything through the EUR base. See proposal.md for motivation and the two delta specs for the behavior contract.

## Goals / Non-Goals

**Goals:**
- Summary exposes `cash_balance` (net deposits, display currency) with one small SQL aggregation reusing existing helpers.
- Dashboard pie adds a `Cash` slice on a holdings+cash denominator, with zero changes to `AllocationPie` itself.

**Non-Goals:**
- No change to "Total Net Worth" metric card, per-holding `weight_pct`, `/portfolio/net-worth`, or any period/P&L math — those stay holdings-only.
- No full cash-ledger accounting (buys/sells do not reduce cash); cash is defined as net DEPOSIT − WITHDRAWAL, per the agreed scope.
- No historical cash-over-time chart; the pie is a current snapshot.

## Decisions

1. **Backend owns the cash number.** Add `cash_balance: float` to `PortfolioSummaryResponse` and compute it in `get_portfolio_summary` with one aggregate query over `transactions` (`transaction_type IN ('DEPOSIT','WITHDRAWAL')`, `asset_id IS NULL`, accounts/user scoped, `transacted_at <= as_of`), summing `net_amount_eur` with the sign of the type (DEPOSIT +, WITHDRAWAL −). *Alternative considered:* computing cash in the frontend from a transactions fetch — rejected because it would duplicate FX conversion logic and add a request; the summary is the single source of truth for dashboard numbers.
2. **EUR base, convert at the edge.** Sum in `net_amount_eur`, then multiply by the existing `_display_conversion_rate(display_ccy, as_of)` — the same mechanism used for all other summary values, so EUR display needs no rate and non-EUR displays stay consistent. Rows with NULL `net_amount_eur` fall back to `net_amount × fx_rate_to_eur` (coalesce), mirroring `_amount_to_eur`. *Alternative:* per-transaction `net_amount` in original currency converted individually — rejected as more FX calls for no accuracy gain.
3. **Backend returns the raw (possibly negative) net; the pie clamps.** The spec keeps the API honest (negative net = withdrawals exceed deposits), while `dashboard-allocation` owns the presentation rule: no `Cash` slice when `cash_balance <= 0`.
4. **Denominator lives in the dashboard page, not the chart.** `page.tsx` computes `denom = Σ holdings.market_value + max(cash_balance, 0)`, re-normalizes asset-class percentages against it, and appends `{ Cash: pct }`. *Alternative:* pushing cash into `AllocationPie` as a prop — rejected because the chart is a pure presentational component used with pre-computed percentages; keeping the math in the page matches the existing pattern.
5. **Cash is unfiltered by period.** The pie is a snapshot ("as of" the summary date); period filters apply to P&L metrics only. The only time bound is `as_of` on the backend aggregation.

## Risks / Trade-offs

- [Risk: raw DEPOSIT sum overstates cash when buys were funded from deposits] → Accepted by scope decision (deposits-net-only definition); the ISP import re-writes current liquidity as a fresh DEPOSIT, so the common workflow stays accurate. Mitigation if needed later: switch to full ledger without touching the API shape.
- [Risk: NULL net_amount_eur rows skew the sum] → Mitigated by the coalesce fallback to `net_amount × fx_rate_to_eur`.
- [Risk: an extra FX call per summary request] → Mitigated: `_display_conversion_rate` is only called when display ≠ EUR and FXService caches by pair+date (Redis + session cache).
- [Risk: pie percentages now disagree with holdings table `weight_pct`] → Accepted by scope decision ("pie only"); documented in the spec so it is a deliberate, visible inconsistency, not a bug.

## Migration Plan

No data migration — the field is computed on read from existing transactions. Deploy backend and frontend together (or backend first; old frontends ignore the extra field). Rollback = revert the two files; nothing persisted changes.

## Open Questions

None blocking. (Legend label defaults to `Cash`; tooltip shows the percentage only, matching existing slices.)
