# Design

## Context

Bond spot pricing already resolves through Borsa Italiana MOT scheda pages (`_borsa_italiana_spot` in `backend/services/market_data_service.py`), with btpfacile.it as fallback (see `add-btpfacile-btp-fallback`). Historical daily prices, however, go only to Polygon → Yahoo (`_get_equity_history`), and those providers have no series for MOT bond ISINs, so `get_historical_prices` returns `[]` for every BOND asset — breaking the history endpoint, period returns, and the analytics portfolio series. Borsa Italiana publishes per-instrument daily history on its chart API: `GET https://grafici.borsaitaliana.it/api/instruments/{ISIN},XMIL,ISIN/history/period` (plus an `/intraday` sibling). That API is protected by an Imperva WAF and expects a session JWT; the open-source `Librefolio/borsaItaliana-scraping` library demonstrates the endpoint is reachable programmatically, so the exact request params, JWT acquisition, and response shape must be pinned by a live spike (task 1) before the parser is written.

## Goals / Non-Goals

**Goals:**
- For BOND/ISIN symbols, serve historical daily OHLCV from the Borsa Italiana chart API first; Yahoo/Polygon become fallback-only for bonds.
- Reuse the existing conventions: `_market_isin` dual-ISIN aliasing, ÷100 normalization (`_normalize_history_rows`), `{date, open, high, low, close, volume}` row shape, and the 6h Redis history cache in `get_historical_prices`.
- Tolerate any chart-API failure (WAF 403, JWT rejection, timeout, malformed JSON) by continuing down the chain: btpfacile embedded series (from `add-btpfacile-btp-fallback`) → Polygon → Yahoo → empty list.

**Non-Goals:**
- No changes to the spot-price chain (Borsa → btpfacile → Yahoo/Polygon) — already covered.
- No intraday chart intervals: `get_chart_ohlcv` (15m/60m/240m) stays Yahoo-only; the Borsa `/intraday` endpoint is out of scope. `D`/`W` chart intervals remain served by Yahoo as today.
- No changes for equities/ETFs/crypto history chains.
- No API, schema, or frontend changes; the history endpoint response shape is unchanged.

## Decisions

1. **Borsa first for BOND history, Yahoo only as fallback.** Yahoo/Polygon have no MOT bond ISIN series, so trying them first wastes two requests and always yields `[]` for bonds; Borsa is the authoritative source. The reorder applies only when `asset_class == "BOND"` or the symbol is an ISIN, so all other asset classes keep the current Polygon → Yahoo order. This matches the user's direction ("use yahoo only as fallback").

2. **Chart API keyed by `{ISIN},XMIL,ISIN`, not by MOT segment.** The existing `_BOND_SEGMENTS`/`_bond_segment_cache` machinery is specific to the MOT HTML scheda URLs; the grafici API identifies instruments as `{ISIN},XMIL,ISIN` directly, so no segment probing is needed — only `_market_isin` alias resolution. The JWT is embedded in the per-instrument chart page `grafici.borsaitaliana.it/summary-chart/{ISIN}-MOTX?lang=en` as `<chart-allinone ... token="eyJ...">`; it is global across instruments and long-lived (exp ≈ 2125), so one in-memory copy with a ~1h TTL (re-fetch on 401) serves all bonds. Spike evidence in `fixtures/README.md`.

3. **One chart-API request per ISIN with `period=MAX`, then local filtering.** `MAX` returns the full listed history (515 rows ≈ 108 KB for a 2-year-old BTP), so a single request covers any [start, end] range; rows are filtered locally — same semantics as the Yahoo/Polygon paths, and cacheable under the existing `market:history:*` key for 6h. Response rows: `history.historyDt[]` with `dt` (YYYYMMDD), `openPx/highPx/lowPx/closePx` (% of nominal), `qty` (volume). Unknown ISIN → HTTP 200 with `status:2304` and no `history` key → empty.

4. **Normalization reuses `_normalize_history_rows`.** Chart-API candles are % of nominal like MOT quotes, so the same ÷100-for-BOND logic applies unchanged; rows with close < 10 are passed through (already per-EUR), missing closes are dropped.

5. **btpfacile sits between Borsa and Yahoo in the history chain.** The btpfacile per-ISIN page embeds a ~2-3 month daily quote series (Chart.js `labels`/`datasets[0].data`); parsing it is scoped in `add-btpfacile-btp-fallback` (its design's "no historical from btpfacile" non-goal is revised there). This change only defines the chain order and the contract: `_btpfacile_history(isin, start, end)` returns the same row shape, ÷100-normalized, date-filtered.

6. **Failure of the chart API is silent (log + fall through), never an exception.** Consistent with every other provider in the service; the WAF/JWT risk is contained because the btpfacile and Yahoo fallbacks (and ultimately the stored Price rows in the portfolio engine) still value the holding.

## Risks / Trade-offs

- [Imperva WAF blocks plain httpx or the JWT expires quickly] → spike task first to capture a working request (cookies + JWT header) and pin it as a fixture; if the WAF proves unusable from the server, the chain degrades to btpfacile → Yahoo → stored Price rows, never worse than today. Consider a short TTL in-memory cache for the JWT to avoid re-fetching it per ISIN.
- [Chart-API response shape/params differ from expectations] → fixture-driven parser tests; unparseable → treated as provider failure.
- [Chart API rate limits under many bond holdings] → history is cached 6h in Redis and analytics fetches are semaphore-limited (6 concurrent), so request volume stays low; failures fall through silently.
- [Borsa history gaps (holidays/suspensions)] → missing days are simply absent, same as Yahoo behavior; consumers already handle irregular series.

## Migration Plan

No data migration; code-only change. Deploy = merge; rollback = revert. Existing stored Price rows and the Yahoo/Polygon fallback are untouched, so behavior for non-BOND assets is identical.

## Open Questions

- (Resolved by the task-1 spike, see `fixtures/README.md` for captured requests/responses.) The WAF is sporadic without a token (cold calls get 401 with an empty body; warm IPs sometimes pass tokenless), so the implementation always sends the Bearer token and treats any non-200/unparseable response as provider failure.
- Long-range depth is bounded by the instrument's listing date (`MAX` = full history since listing), which matches the current UX (Yahoo ranges are also bounded).
