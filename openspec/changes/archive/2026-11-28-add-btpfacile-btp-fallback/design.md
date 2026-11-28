# Design

## Context

Bond pricing lives in `backend/services/market_data_service.py`. The current chain for a BOND/ISIN symbol is: `_borsa_italiana_spot()` tries every MOT path segment (`_borsa_italiana_page` returns `None` on any non-200 — 404, 429, 5xx — or exception), then `_get_equity_price()` falls back to Polygon → Yahoo; the portfolio engine finally falls back to the newest stored `Price` row (`portfolio_engine.py` ~line 597). The daily refresh (`workers/tasks/market_data_tasks.py::_refresh_bond_prices`) uses `borsa_italiana_official_close()` and writes `Price` rows with `source="BORSA_ITALIANA"`. See proposal.md for why a fallback is needed.

btpfacile.it exposes per-ISIN pages at `https://btpfacile.it/it/btp/{ISIN}` carrying the live quote as % of nominal ("prezzo di 76,77") and an "ultima quotazione del 02/10/2026 17:29" timestamp, plus a list page (`/it/btp-rendimenti-netti-in-tempo-reale`) with an ISIN → "Ultimo" quote table. Quotes use the same % -of-nominal convention as MOT, so the existing ÷100 normalization applies unchanged.

## Goals / Non-Goals

**Goals:**
- Insert btpfacile.it between Borsa Italiana and Yahoo/Polygon in the BOND chain, for spot prices and the daily close refresh.
- Keep behavior identical when Borsa Italiana works (btpfacile is never contacted).
- Tolerate any btpfacile failure silently (404 for non-BTP ISINs included).

**Non-Goals:**
- No btpfacile support for BOT/CCT/CTZ (no pages there; they 404 and fall through).
- No intraday history from btpfacile: the embedded chart is daily-only and covers roughly the last 2-3 months, so it serves as a short-range fallback series only; long ranges and intraday chart intervals stay on the Borsa Italiana chart API / Yahoo (see `add-borsa-italiana-btp-history`). Yahoo/Polygon remain the last-resort fallback for bond history.
- No frontend, API, or DB schema changes (`Price.source` is free-form `String(30)`; uniqueness is per `(asset_id, price_date, price_type, source)`).

## Decisions

1. **Per-ISIN page as the fetch target, not the list page.** One small request per bond instead of downloading/parsing a huge multi-hundred-row table per lookup. The list page remains a possible secondary parse strategy if per-ISIN markup proves unstable. Consequence: the exact HTML markers for the quote and the "ultima quotazione" timestamp must be captured from a live page during implementation and pinned as test fixtures (same approach as the existing BORSA_HTML fixtures).

2. **Fallback triggers on any Borsa failure, not only 429.** `_borsa_italiana_page` already collapses 404/429/5xx/exception into `None`, so "all segments returned None" is the single trigger condition. Distinguishing error classes would add complexity without changing behavior: btpfacile is cheap and tried once per miss.

3. **Reuse `_market_isin` alias resolution before the btpfacile lookup.** btpfacile lists market ISINs; dual-ISIN retail BTPs (placement ISIN in custody) must be mapped exactly like the Borsa path. The returned price stays attributed to the placement-ISIN asset.

4. **Reuse `_borsa_price_per_eur` (÷100) for normalization.** Same % -of-nominal convention; keeps `quantity(nominal) × price = market value` consistent across BORSA_ITALIANA, BTPFACILE, Yahoo, and stored rows.

5. **New methods rather than overloading the `_borsa_italiana_*` names.** `_btpfacile_page(isin)`, `_btpfacile_spot(isin)`, `_btpfacile_close(isin)` mirror the Borsa methods (same `_http` client, same UA header, `None` on any failure). Wiring: in `get_price`'s BOND branch and in `_get_equity_price`'s BOND branch, try `_borsa_italiana_spot` → `_btpfacile_spot` → Yahoo/Polygon. This also removes the current double Borsa fetch on the failure path (`get_price` calls `_borsa_italiana_spot`, then `_get_equity_price` calls it again) by having each call site run the chain once.

6. **Daily refresh: fall back inside the close path.** `_refresh_bond_prices` calls `borsa_italiana_official_close`; on `None` it tries `_btpfacile_close`, which returns (price, quote-timestamp) parsed from the per-ISIN page, and stores the row with `source="BTPFACILE"`. Date = parsed "ultima quotazione" timestamp when plausible (reuse the same ~2-year plausibility window idea as `_parse_borsa_close_date`), else the run date (midnight UTC, like the ETF branch). The existing per-source dedup check means re-runs don't duplicate.

7. **No negative caching.** Borsa failures aren't negatively cached today; keep symmetric behavior. The 60s Redis spot cache in `get_price` already prevents hammering within a minute once any price is found.

8. **History extension: reuse the same per-ISIN page, parse the embedded chart.** The page already fetched for the spot quote carries a server-rendered Chart.js block (`labels: ['29 lug', ...]` and `datasets: [{ data: ['99.78', ...] }]` — daily quotes as dot-decimal strings, % of nominal, ~2-3 months deep). `_parse_btpfacile_history(html, start, end)` extracts the two parallel arrays, maps Italian `D mon` labels to dates, and `_btpfacile_history(isin, start, end)` returns the standard `{date, open, high, low, close, volume}` rows (quote-only: OHLC = close, volume 0), ÷100-normalized and filtered to [start, end]. No extra HTTP request is needed when the page was already fetched, but the history method fetches it independently for simplicity and caching symmetry. Chain position (per `add-borsa-italiana-btp-history`): Borsa Italiana chart API → `_btpfacile_history` → Yahoo/Polygon.

## Risks / Trade-offs

- [btpfacile markup changes / page structure differs from search snippets] → pin captured HTML as fixtures in tests; parse with anchored regexes and treat unparseable as `None` (falls through to Yahoo).
- [btpfacile rate-limits us too] → single request per ISIN per spot call, 60s Redis cache upstream; failure degrades to the pre-existing chain, never worse than today.
- [Quote timestamp missing or implausible] → fall back to run date for the Price row, mirroring the ETF branch behavior.
- [Stale btpfacile quote during Borsa outage] → acceptable: it is a fallback, and the stored-Price-row fallback still exists one level deeper.
- [Chart labels carry no year ('29 lug') and the series can cross Dec→Jan] → infer the year from the quote timestamp on the same page (ultimo aggiornamento) walking backwards from the last label; reject label sequences whose inferred dates fall outside a ~1-year plausibility window. Unparseable chart → None (falls through to Yahoo), never fabricated dates.
- [btpfacile chart depth is only ~2-3 months] → history requests for longer ranges simply get the available sub-range; Borsa chart API (primary) covers long ranges, so this only matters when Borsa is down.

## Migration Plan

No data migration. Deploy is a code-only change; rollback = revert the commit. Existing `BORSA_ITALIANA` Price rows are untouched; `BTPFACILE` rows only appear when Borsa fails during the daily refresh.

## Open Questions

- Exact shape of the embedded chart arrays across different BTP pages (single dataset vs multiple, label format with/without year) — pinned against the captured fixture `fixtures/btpfacile_IT0005622128.html` and, if needed, one more live capture during implementation.
- Whether btpfacile lists any dual-ISIN placement ISINs directly — if so the alias map still applies first, which is the safe order regardless.
