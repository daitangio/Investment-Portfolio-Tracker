# Tasks

## 1. Spike: Borsa Italiana chart history API

- [x] 1.1 Live-spike `https://grafici.borsaitaliana.it/api/instruments/{ISIN},XMIL,ISIN/history/period` for a known BTP (e.g. IT0005622128): capture the exact query params (period/range/resolution), how the Imperva WAF session JWT is obtained (scheda page HTML vs token endpoint, cookie requirements), and the raw JSON response shape; save sanitized request/response fixtures under `openspec/changes/add-borsa-italiana-btp-history/fixtures/`. Verify: fixture files exist and document the working request (headers/params) in a README comment. — DONE: JWT is embedded in `grafici.borsaitaliana.it/summary-chart/{ISIN}-MOTX` (`<chart-allinone token="...">`, global, exp≈2125), sent as `Authorization: Bearer`; `?period=MAX` returns full history (`history.historyDt[]`, dt/openPx/highPx/lowPx/closePx/qty); fixtures + README saved.
- [x] 1.2 Confirm behavior on WAF rejection (403) and on an unknown ISIN, and record status codes/response bodies as fixtures. Verify: fixtures saved; a short note in design.md's Open Questions is resolved with the findings. — DONE: unknown ISIN → HTTP 200 `status:2304` without `history` key (fixture saved); tokenless/malformed-token calls sporadically get HTTP 401 empty body (WAF is IP-reputation based; valid token = 200 5/5); design.md Open Questions resolved.

## 2. MarketDataService: Borsa Italiana history fetch + parse

- [x] 2.1 Add `_GRAFICI_BASE`, a JWT/session helper (fetch summary-chart page → extract `<chart-allinone token>` JWT, cached in-memory 1h, re-fetched on 401 with one retry), and `_borsa_italiana_history(isin, start, end)` to `backend/services/market_data_service.py`, applying `_market_isin` alias resolution and requesting `{market-ISIN},XMIL,ISIN/history/period?period=MAX` with `Authorization: Bearer`. Verify: `cd backend && ../.venv/bin/python -m pytest tests/test_borsa_history.py -q` passes (FakeHttp against spike fixtures) + live smoke from host: IT0005622128 → 20 normalized rows for Nov 2026, alias IT0005442089 → market ISIN IT0005442097 close 0.7681.
- [x] 2.2 Add `_parse_grafici_history(json, start, end)` producing `{date, open, high, low, close, volume}` rows (`YYYY-MM-DD` from `dt` YYYYMMDD, missing/invalid closes dropped, filtered to [start, end], unknown-ISIN `status:2304` → []) and run them through the existing `_normalize_history_rows` (÷100 for BOND). Verify: parser unit tests against fixtures pass.

## 3. Wire the history chain (Borsa first, Yahoo only as fallback)

- [x] 3.1 In `_get_equity_history`, when `asset_class == "BOND"` or the symbol is an ISIN, try `_borsa_italiana_history` → `_btpfacile_history` (getattr-guarded; lands with add-btpfacile-btp-fallback 5.x) → existing Polygon → Yahoo chain, returning the first non-empty result. Non-BOND symbols keep the current chain untouched. Verify: `tests/test_borsa_history.py` asserts Borsa is queried first for BOND (Yahoo/Polygon NOT queried when Borsa returns rows), Yahoo IS queried when Borsa 403s/returns empty, the btpfacile hook is used between them when present, and non-BOND symbols never touch grafici.
- [x] 3.2 The 6h Redis cache in `get_historical_prices` caches the final rows regardless of provider (unchanged code path). Verify: `test_get_historical_prices_caches_final_rows` — fake cache shows one HTTP fetch for repeated calls and the `market:history:*` key stored with 6h TTL.

## 4. Tests and verification

- [x] 4.1 Fixture-based tests in `backend/tests/test_borsa_history.py` (16 tests): token parsing, chart-API response parsing from the live MAX fixture, range filtering, invalid-row dropping, unknown-ISIN empty, alias resolution, ÷100 normalization, 401 token-refresh retry, WAF-down → empty, chain ordering (Borsa first / btpfacile hook / Yahoo fallback / non-BOND untouched), cache behavior. Verify: `cd backend && ../.venv/bin/python -m pytest tests/test_borsa_history.py tests/test_borsa_italiana.py tests/test_btpfacile.py -q` passes.
- [x] 4.2 Run the full backend suite and confirm no regressions. Verify: `cd backend && ../.venv/bin/python -m pytest tests -q` (i.e. `make test`) exits 0. — 178 passed (162 pre-existing + 16 new).
