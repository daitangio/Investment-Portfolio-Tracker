# Design

## Context

See proposal.md — Why. Today `_build_portfolio_series` (backend/services/analytics_engine.py) does:

```
price_df = pd.concat(frames, axis=1).ffill()        # outer join of per-symbol dates
portfolio_values = Σ (price_df[sym] / last[sym]) × w[sym] × total_mv
result = portfolio_values.dropna()
```

`ffill()` cannot fill dates **before** a symbol's first price, so a symbol listed mid-range leaves leading `NaN`s; `0.0 + NaN = NaN` poisons the whole daily sum and `dropna()` clips the series to the latest first-price date across holdings. A holding with no history at all is already excluded from `frames` today, but its weight silently vanishes (weights no longer sum to 1 over the included symbols).

## Goals / Non-Goals

Goals:
- Series covers the full requested range regardless of individual listing dates.
- Weights sum to 1 over the holdings actually included in the series.

Non-Goals:
- Daily portfolio replay (historical quantities/FX per day) — the series stays "current holdings reconstructed backward at historical prices", per the existing code comment.
- Any API/payload shape change; the frontend stays untouched.
- Fixing the Polygon 429/403 rate-limit storm (separate provider concern).

## Decisions

### D1: Backfill pre-listing prices instead of re-normalizing weights daily
After `ffill()`, also apply `price_df = price_df.bfill()` for leading NaNs.

- Chosen: matches the existing "current prices replayed backwards" model — the bond contributes a flat pre-listing segment at its first known price, which is the honest reading given we do not know what the portfolio was worth before anyway (no daily replay). One line, no weight bookkeeping.
- Alternative considered: zero-weight the holding before listing and re-normalize weights per day. Financially purer (the bond did not exist), but changes the curve shape discontinuously at listing and adds per-day weight logic for a model that is already an approximation.

#### Mechanics: how the series is extended, and with which value

The series is a weighted sum of *normalized* prices (current weights replayed backward — the existing model):

```
portfolio_values(t) = SUM_i  w_i * (P_i(t) / P_i(T)) * MV_total
                      where T = last day, w_i = current weight
```

Today, `price_df` after `pd.concat(frames, axis=1).ffill()` for a late-listed bond:

```
date          SPY-like   IT0005735201 (listed Oct 27)
2026-09-14      1.031      NaN      <- ffill cannot help: nothing before
2026-09-15      1.028      NaN         the first price to forward-fill
...
2026-10-26      1.010      NaN
2026-10-27      1.008      0.9942   <- first close on Borsa MOT
2026-10-28      1.006      0.9945
...
```

`NaN * w = NaN` poisons the whole daily sum and `dropna()` deletes the day. Adding `.bfill()`:

```
date          SPY-like   IT0005735201
2026-09-14      1.031      0.9942   <- bfill: first valid value pulled back
2026-09-15      1.028      0.9942
...
2026-10-26      1.010      0.9942
2026-10-27      1.008      0.9942   <- its own first close
2026-10-28      1.006      0.9945   <- real data resumes
```

The extension value is the holding's **first available historical close** — for a BTP Valore, its MOT listing close in % of nominal. Pre-listing, the holding contributes a flat segment at `w_i * MV * (P(T0)/P(T))`, where T0 is its listing date. Note the factor `P(T0)/P(T)` is the holding's own return since listing: the pre-listing segment shows no volatility before the instrument existed, but its listing-to-today return stays baked into the level. (Illustration: first close 0.9942 -> last 0.9975, so the pre-listing contribution sits at ~99.7% of the current weight — essentially flat, as bonds move little.)

The pre-listing segment is an extrapolation — we pretend the holding existed at its first quoted price. That is the same class of approximation the series already makes everywhere else (it assumes today's quantities existed in January too); the chart's "curves are indexed to the selected period start" label keeps that framing honest.

Why first close rather than alternatives:

| Candidate value                      | Verdict                                                                                                                   |
| ------------------------------------ | ------------------------------------------------------------------------------------------------------------------------- |
| First market close (bfill)           | The market's first opinion; asset-class agnostic (works for a bond listing and a future IPO'd stock); standard convention |
| Nominal/par (100)                    | Only meaningful for bonds — no equivalent for an equities/ETF listing; would invent a price the market never printed      |
| Today's price (last close)           | Nearly identical visually, but erases the holding's listing-to-today return from the flat segment — first close keeps it  |
| Exclude + re-normalize weights daily | Financially purest, but creates a discontinuity at T0 and per-day weight logic for an already-approximate model           |

Edge case: `bfill` does nothing for a symbol whose column is all NaN — that is D2's job: holdings with no history at all are excluded from `frames` (as today) and weights are re-normalized over what remains.

### D2: Re-normalize weights over symbols present in `price_df`
Compute weights from the holdings whose symbols have a non-empty frame (i.e. after provider failures), dividing each market value by the sum of included market values rather than `total_mv`.

- Today a provider failure (e.g. the BTP with no history before the alias fix) both drops the symbol AND shrinks every weight proportionally; re-normalizing keeps the curve's percentage returns correct for the included slice.
- Alternative: keep `total_mv` denominator and accept a scaled-down curve — rejected: returns indexed to period start would still be right, but the "value" axis would silently under-report, and mixed failures would make periods incomparable.

### D3: No cache/versioning changes
The `market:history:*` (6h) and `analytics:...:portfolio-value-history` (300s) Redis TTLs already expire the stale truncated payloads; no key changes needed. Deploying the fix plus waiting out (or flushing) the analytics keys is sufficient.

## Risks / Trade-offs

- [Flat pre-listing segment slightly understates volatility before a listing] → acceptable: the whole series is an approximation at current weights; the alternative (daily re-normalization) adds complexity for marginal fidelity.
- [`bfill()` also fills interior gaps caused by transient provider gaps] → `ffill()` already handles interior gaps; `bfill()` only matters for leading NaNs, so behavior on interior gaps is unchanged.
- [Series start may now predate some holdings' existence, which can look odd to users] → the chart already says "curves are indexed to the selected period start"; a flat segment is interpretable.

## Migration Plan

Deploy backend (auto-reload in dev; normal rebuild for prod). Flush `analytics:*:portfolio-value-history:*` Redis keys (300s TTL makes this optional) so stale truncated payloads disappear immediately. Rollback = revert the commit; cached payloads self-heal via TTL.

## Open Questions

None — the design follows the direction agreed during exploration (backfill, weight re-normalization).
