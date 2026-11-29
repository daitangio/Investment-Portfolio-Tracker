# Design

## Context

The app is EUR-pivot (change `2026-11-28-rebase-internal-currency-to-eur`): every transaction freezes `fx_rate_to_eur` / `net_amount_eur` / `price_per_unit_eur`, and `services/portfolio_engine.py` already replays FIFO lots producing per-sell realized gains (`realized_gain`, `realized_fx_events`). The AU/ATO tax layer was deleted; `User.tax_country` exists but is unused; `Transaction.tax_withheld` exists but is unused. Intesa Sanpaolo trades land as `source="INTESA_TRADE"`, `institution="intesa_sanpaolo"`, EUR-native, with BOND quantity = nominal EUR and price normalized ÷100. No tax router or tax page exists. See proposal.md for motivation and specs for requirements.

## Goals / Non-Goals

**Goals:**
- Jurisdiction-generic tax surface (`/api/v1/tax/*`, `/dashboard/tax`) with Italy as the first panel.
- Italy computation reuses the FIFO engine rather than duplicating lot matching.
- 12.5% vs 26% decided solely by `assets.is_government_bond` (explicit flag, set at import).
- No new tables: minusvalenze carry-forward is computed from transactions.

**Non-Goals:**
- Importing bond coupons (cedole) from Intesa documents — separate change `add-tax-coupon-import`. INTEREST rows are classified if present.
- IVAFE (0.2% on foreign-held assets), regime del risparmio, 730/Redditi form generation — future.
- Other jurisdictions (AU/US) — shell placeholders only.
- Editing `is_government_bond` from the UI in this change (flag is set at import; manual correction can come later).

## Decisions

### D1: Reuse the FIFO engine, don't fork it
`italy_tax_engine.py` instantiates `PortfolioEngine` and replays transactions in date order up to end-of-year, capturing per-SELL realized gains (the engine already computes lot-level gains with FX to EUR). Alternative: re-implement lot matching in the tax engine — rejected: duplicates the trickiest logic (fees allocation, FX, partial fills) and will drift. The tax engine subscribes to the engine's per-transaction events (or re-derives rows from `realized_fx_events` + lot gains) rather than changing the engine's public output.

### D2: One new column, no new tables
`assets.is_government_bond BOOLEAN NOT NULL DEFAULT false` via Alembic. Minusvalenze carry-forward is derived per query from realized losses of the last 4 years — no `tax_year_settings`-style storage (the old table was dropped for being write-only). Alternative: a per-year settings table — rejected: "less is more", and losses are fully derivable from transactions.

### D3: Gov-bond detection at import time, stored explicitly
ISP trade-PDF and patrimonio importers match the bond description against government-bond markers (BTP, BOT, CCT, CCTeu, BTP Italia/Valore/Più, …) and set the flag on the Asset. The tax engine never re-guesses. Alternative: decide at query time from name/ISIN — rejected: fragile, and the user explicitly asked for an explicit flag.

### D4: Rates as engine constants, not config
12.5% / 26% and the 4-year carry-forward are constants in `italy_tax_engine.py` (Italian law parameters, change rarely). Alternative: `config.py` settings — rejected: adds config plumbing for values that change once per decade; the old `config.py` AU tax settings were deleted for the same reason.

### D5: Loss offset semantics
Within a year, minusvalenze offset plusvalenze of any asset class (Italian regime amministrato allows offsetting within the same income category; gov-bond 12.5% gains and 26% gains are both "rendite finanziarie" for offset purposes). Carry-forward applies unused losses from years Y-1..Y-4 in chronological order. Residual carry-forward is reported per originating year.

### D6: Router shape allows future jurisdictions
`routers/tax.py` exposes `GET /tax/jurisdictions` plus an `it` sub-router; future `au`, `us` sub-routers mount the same way. Frontend `/dashboard/tax/page.tsx` renders tabs from `/tax/jurisdictions` and dynamic panel components; only `ItalyPanel` exists now.

### D7: `tax_withheld` = ritenute già operate
The bank withholds at source under regime amministrato; the engine sums `tax_withheld` on transactions in the year (the ISP importer currently folds IMPOSTA SUL RATEO into `fees` — that stays a cost, not a withholding). `net_tax = tax_due − tax_withheld` (signed; displayed floored at 0).

## Risks / Trade-offs

- [Engine replay cost for long histories] → replay only up to the requested year-end, cache per (user, year) in Redis like other computed views; year-scoped queries are naturally bounded.
- [ISP importer folds rateo tax into fees] → cost basis is slightly reduced, which slightly lowers gains; acceptable and matches what the bank actually charges. Surfacing it separately is a `add-tax-coupon-import`-adjacent refinement.
- [Flag misclassification] → heuristics can miss an exotic gov bond; mitigated by the flag being explicit and set on every re-import, and correctable later via an asset edit UI.
- [Loss offset across rate buckets] → we offset losses against total gains before splitting buckets; simpler and matches the "single rendite finanziarie base" treatment. If the commercialista needs bucket-strict allocation, that is a follow-up.

## Migration Plan

1. Alembic revision adds `assets.is_government_bond` (server default `false`) — additive, non-destructive; downgrade drops it.
2. Deploy backend (new router + engine) and frontend (new page + sidebar entry) — purely additive, no breaking API changes.
3. Backfill: the migration itself sets `is_government_bond` on pre-existing BOND assets using the same `is_government_bond_name()` heuristic as the importers; re-importing an ISP file also refreshes the flag. Before the migration, the column defaults to false so nothing breaks.
4. Rollback: remove router/page; column drop is a separate explicit migration, never bundled.

## Open Questions

- Exact gov-bond name marker list (maintained in one shared helper used by both importers) — resolved during implementation, does not change specs.
- Whether INTEREST rows for gov bonds arrive net or gross of the 12.5% — the `add-tax-coupon-import` change will define it; the engine treats INTEREST gross amounts and computes imposta itself.
