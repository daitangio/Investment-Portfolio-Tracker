# Design

## Context

Both Intesa importers classified any non-bond instrument as `asset_class="ETF"` with `exchange="ETFPLUS"` (`isp_portfolio_import._parse_holding_row`, `isp_trade_import.parse_trade_block` + both confirm paths). The correct type is already present in the source documents: the patrimonio sheet groups holdings under "Totale Azioni" / "Totale Titoli di stato" / "Totale ETF" / "Totale ETC/ETN" total rows, and the trade PDF's "Sede di Esecuzione" reads e.g. "IT MTA Azioni", "IT ETFP ETF", "IT MOT TIT.STATO CLEAN". See proposal.md - Why.

## Goals / Non-Goals

- Goals: classify snapshot holdings by section total; classify trades by sede; store the matching Borsa Italiana segment (MOT/ETFPLUS/MTA) as `Asset.exchange`; keep bond %-of-nominal normalization and all existing dedup/replace semantics intact; keep live pricing working for equity ISINs.
- Non-Goals: no one-off repair script for Asset rows already stored with ETF/ETFPLUS (re-importing the file now corrects them in place — see below); no change to ETF/bond pricing paths (`etf-market-data`, `bond-market-data` specs untouched); no change to the daily `refresh_bond_prices` worker scope (EQUITY assets price via the Yahoo ticker resolved at confirm plus the snapshot Price-row fallback).

## Decisions

1. **Section totals as the classification authority (snapshot).** The "Totale ..." row closes the block of holdings above it, so `parse_patrimonio` buffers ISIN rows and flushes them with the section when the total row is hit (leftover rows after the last total keep the old heuristic). Rationale: the section is explicit bank data, far more reliable than name heuristics; the per-row fiscal-value bond check stays for price normalization (bonds quote % of nominal) and as fallback. Word-boundary regex matching (`\bAZION`, `\bETF|\bETC|\bETN`, `\bSTATO|\bOBBLIGAZ`) so "Obbligazioni" does not trip the Azioni rule — caught by a failing test during implementation.
2. **Sede as the classification authority (trades).** Venue keywords checked in order: bond keywords (MOT/HMTF/TIT.STATO/BOND) → BOND, then `ETF` (covers "IT ETFP ETF") → ETF, then `MTA`/`AZION` → EQUITY; bond description prefix remains as fallback, default ETF (unchanged for unknown venues). Rationale: matches the observed PDF values; conservative ordering keeps existing bond detection first.
3. **Single exchange mapping.** `exchange_for_asset_class()` in `isp_portfolio_import.py` maps BOND→MOT, ETF→ETFPLUS, else→MTA; both confirm paths use it instead of the inline `"MOT" if ... else "ETFPLUS"`. Rationale: one source of truth; EQUITY maps to MTA (Mercato Telematico Azionario), where Intesa-listed azioni trade.
4. **Equity pricing via the existing ISIN→ticker resolution.** Confirm already calls `resolve_isin_to_ticker` for all non-BOND assets; for an equity ISIN the ETFPlus scheda lookup misses and the Yahoo search returns quoteType EQUITY (e.g. ENEL.MI), stored as `polygon_ticker`. With asset_class="EQUITY", `_get_equity_price` skips the ETFPlus/MOT branches and prices via Polygon/Yahoo on that ticker. No market-data changes needed.
5. **Re-import corrects the stored asset in place.** `get_or_create_asset_by_isin` (used only by the two ISP importers) previously returned an existing ISIN row unchanged, so re-importing never fixed a stale ETF/ETFPLUS classification. It now updates `asset_class`/`exchange` when the fresh import's values differ (never overwriting a non-null exchange with null). This is what makes "re-import ENEL" actually repair the row.

## Risks / Trade-offs

- [Risk] Sheet layouts without section totals (older files) silently keep the old ETF default for equities → Mitigation: fallback heuristic unchanged, and the preview table shows asset_class so misclassification is visible before confirm.
- [Risk] Pre-existing DB assets imported before this fix keep ETF/ETFPLUS until re-imported → Mitigation: `get_or_create_asset_by_isin` now updates class/exchange on re-import (decision 5); a bulk repair script remains a possible follow-up.
- [Risk] ETC/ETN (e.g. gold ETC) classified ETF → accepted: they trade on ETFPlus and price per unit, so ETF is the correct pricing class.
- [Risk] Daily refresh worker only covers BOND+ETF, so EQUITY assets get no scheduled Borsa close → accepted for this change: live spot pricing via the resolved Yahoo ticker covers hydration; the snapshot Price row is the fallback.

## Migration Plan

No DB migration and no API change. Deploy = code deploy; users re-import the patrimonio file (or trade PDFs) to get corrected classes on new rows. Rollback = revert the two importer files; behavior returns to the ETF default.

## Open Questions

- Whether to add a one-off repair script for assets already imported as ETF/ETFPLUS (left out of scope; can be a follow-up change).
