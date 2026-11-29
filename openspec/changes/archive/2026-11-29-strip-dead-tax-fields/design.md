# Design

## Context

The ATO tax engine and `/tax/ato/*` endpoints are already deleted; the dashboard Tax Split card was replaced by a Cash card in `add-cash-to-allocation-pie`. Remaining dead tax surface (all verified by grep to have zero logic consumers):

- ST/LT split: `PortfolioState.realized_gain_short/long` + unused `realized_gains_by_currency` (`portfolio_engine.py:84-86`), `RealizedFxEvent.kind` (`:72`), the `>= 365 days` classification in `_apply_sell` (`:354-362` — the only place gains are realized; `_apply_transfer_out` explicitly does not), `PortfolioSummary.total_realized_gain_short/long` (`:137-138`), split branches in the EUR/display conversion (`:798-837`), and the split keys in `_serialize_summary` (`:869-870`).
- API: `total_realized_gain_short/long`, `period_realized_gain_short/long` in `PortfolioSummaryResponse` (`routers/portfolio.py:85-86,99-100`); `PeriodMetrics` split fields and their computation (`_compute_period_metrics`, `:476-477,501-503,541-542`); `is_taxable` in account models/mapping/update (`:34,44,196,581`); franking response fields (`routers/transactions.py:58-59,132-133`).
- DB: `accounts.is_taxable` (`models.py:53`), `transactions.franking_pct/franking_credit` (`:130-131`), orphaned `tax_year_settings` table (created by `20260811_01`, no ORM model).
- Seeds: `is_taxable=False` in both `seed_dev_data.py` copies.
- Tests asserting on removed fields: `test_portfolio_currency.py:121,127`, `test_portfolio_cash_balance.py:36-37`.

## Goals / Non-Goals

**Goals:** remove the dead fields end to end (engine → API → DB → seeds → tests) while keeping `total_realized_gain` and `period_realized_gain` values identical; keep the Redis summary cache working across the schema change.

**Non-Goals:** no CGT discount / franking computation is introduced; `tax_withheld` stays (used by `_amount_to_eur`); old alembic files are never edited; no frontend code changes (already clean).

## Decisions

1. **Keep one realized accumulator.** Replace `realized_gain_short/long` in `PortfolioState` with a single `realized_gain: Decimal` (used by the legacy fallback path when no FX events exist), and drop `kind` from `RealizedFxEvent` — the conversion loop sums all events into one `realized_eur`. *Alternative:* keep the split internally and strip only at the API edge — rejected: the whole point is removing dead computation, and the 365-day rule has no consumer.
2. **Period realized from the total.** `_compute_period_metrics` computes `realized = current.total_realized_gain − start.total_realized_gain` directly instead of summing two diffs — same value, one less concept.
3. **New migration, never edit old ones.** One new alembic revision on head `20261128_02` drops the three columns and the `tax_year_settings` table, with a symmetric downgrade that re-creates them. Applying it is destructive on DBs holding those columns — dev-only data expected; flagged in proposal as BREAKING deploy note.
4. **Cache-key version bump, not tolerant parsing.** Cached summaries are rebuilt via `PortfolioSummary(**cached)` for historical as_of dates; old Redis entries contain the removed keys and would raise TypeError. Bumping the cache key prefix (`portfolio:...:summary:v2:...`) cleanly orphans old entries (TTL 3600s) instead of adding defensive key filtering.
5. **All removals in one delta on `portfolio-valuation`.** No existing spec covers accounts/transactions API surface; rather than invent near-duplicate capabilities, the delta records the absence contracts there.

## Risks / Trade-offs

- [Risk: breaking API consumers outside the repo] → Accepted and marked BREAKING; in-repo consumers verified absent by grep. Frontend type fields were already removed.
- [Risk: old Redis cache entries crash deserialization] → Mitigated by cache-key version bump (decision 4).
- [Risk: dropping columns loses data] → Dev databases only; downgrade restores columns (empty) — noted in migration docstring. Applying the migration is a destructive DB op and must not be run without the user's go-ahead.
- [Risk: tests reference removed fields] → Covered in tasks: `test_portfolio_currency.py` switches to `total_realized_gain`; `test_portfolio_cash_balance.py` drops the kwargs.

## Migration Plan

1. Code changes land first; API serves responses without the removed fields (frontend already ignores them).
2. `alembic upgrade head` applies the drop migration — run only when the user authorizes it (destructive). Rollback: `alembic downgrade -1` restores columns/table.

## Open Questions

None blocking.
