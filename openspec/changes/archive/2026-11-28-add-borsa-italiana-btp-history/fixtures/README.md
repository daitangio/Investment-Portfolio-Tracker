# Spike fixtures — Borsa Italiana chart history API (captured 2026-11-28)

## Working request (verified from host, curl)

1. Get a session JWT from the per-instrument chart page (no WAF on this page):
   `GET https://grafici.borsaitaliana.it/summary-chart/{ISIN}-MOTX?lang=en`
   The HTML embeds it in the web component:
   `<chart-allinone code="IT0005622128" exchcode="XMIL" url="https://grafici.borsaitaliana.it/api/" token="eyJ..." ...>`
   → regex: `token="([^"]+)"` inside a `<chart-allinone` tag.
   The token is GLOBAL (identical across instruments) and long-lived (JWT `exp` ≈ year 2125, `iat` 2026-07-08), so it can be cached in-memory (suggested TTL 1h, re-fetch on 401).
   See `grafici_summary_chart_page.html` (token sanitized).

2. History request:
   `GET https://grafici.borsaitaliana.it/api/instruments/{ISIN},XMIL,ISIN/history/period?period=MAX`
   Header: `Authorization: Bearer <token>`, plus the usual browser User-Agent.
   `period` is REQUIRED (missing → HTTP 200 with `{"status":400,"message":"Parameter 'period' is missing"}`).
   Supported periods observed: 1M, 3M, 6M, 1Y, 2Y, 5Y, MAX. `MAX` returns the full listed history
   (515 rows, 2024-11-14 → 2026-11-27 for IT0005622128, ~108 KB) — strategy: always request MAX, filter to [start, end] locally.

## Response shape (see `grafici_history_MAX_IT0005622128.json`, `grafici_history_1M_IT0005622128.json`)

```json
{"transco": {"code": "IT0005622128", "codification": "ISIN", "exchCode": "XMIL"},
 "history": {"historyDt": [
   {"dt": "20261028", "openPx": 99.546, "closePx": 99.57, "highPx": 99.57, "lowPx": 99.515,
    "lastPx": 99.57, "qty": 1.0214E7, "volNbTrade": 104.0, "volCap": 1.01656131E7,
    "setPx": 99.526268, "tickSizeRule": "ERX_39", "vwap": 99.526269}, ...]}}
```

- Rows ascending by `dt` (`YYYYMMDD`), prices are % of nominal (~99.5 → ÷100 like MOT quotes), `qty` = volume.
- Unknown ISIN → HTTP 200 with `{"status":2304,"entityID":"euronext","view":"HISTORY",...}` and NO `history` key
  (see `grafici_history_unknown_isin.json`) → parse as empty.

## WAF / auth behavior (Imperva/Incapsula)

- With a valid Bearer token: 200 consistently (5/5).
- Without/with a malformed token: sporadic — cold requests get HTTP 401 with an EMPTY body
  (observed on first-ever call and mixed into a 5-request probe: `200 401 200 401 401`); once the IP is
  "warm" some tokenless requests pass. Conclusion: always send the Bearer token; treat any non-200 or
  unparseable body as provider failure and fall through the chain.
- The API works without Incapsula cookies when the Bearer token is present.
