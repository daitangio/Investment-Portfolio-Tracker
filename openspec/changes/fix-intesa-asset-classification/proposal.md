# Proposal

## Why

Intesa Sanpaolo imports mis-classified Italian equities (azioni) as ETFs: any patrimonio-sheet holding that was not detected as a bond became `asset_class="ETF"` with `exchange="ETFPLUS"`, and any trade whose "Sede di Esecuzione" was not a bond venue did the same. So ENEL (IT0003128367, an MTA stock) was stored as an ETFPLUS instrument, which mislabels it in the UI, groups it with funds in allocation analytics, and routes its pricing through the ETFPlus scheda path instead of a Yahoo equity ticker. The sheet/PDF already carry the true instrument type — the sheet's "Totale Azioni" section totals and the trade PDF's venue string ("IT MTA ...", "IT ETFP ETF", "IT MOT TIT.STATO CLEAN") — they were simply not used for classification.

## What Changes

- Snapshot importer (`backend/services/isp_portfolio_import.py`): holdings are classified by the "Totale ..." section total that closes their block — "Totale Azioni" → `EQUITY`, "Titoli di stato"/"Obbligazioni" → `BOND`, "ETF"/"ETC/ETN" → `ETF` (word-boundary matched so "Obbligazioni" does not read as "Azioni"). Rows without a section keep the previous heuristic (fiscal-value bond check + bond description prefix, else ETF). Bond %-of-nominal price normalization is unchanged.
- Trade importer (`backend/services/isp_trade_import.py`): asset class is derived from "Sede di Esecuzione" — `MOT`/`HMTF`/`TIT.STATO`/`BOND` → `BOND`, `ETF` (e.g. "IT ETFP ETF") → `ETF`, `MTA`/`AZION` → `EQUITY`; description-based bond prefix remains as fallback, otherwise ETF (unchanged default).
- New shared mapping `exchange_for_asset_class()`: `BOND` → `MOT`, `ETF` → `ETFPLUS`, anything else (i.e. `EQUITY`) → `MTA`; used by both confirm paths when creating the Asset.
- Equities keep live pricing: confirm still resolves the ISIN to a Yahoo ticker via `resolve_isin_to_ticker` (Yahoo quoteType EQUITY, e.g. `ENEL.MI`) for all non-BOND assets.
- Tests: section-mapping and venue-classification unit tests plus confirm-path exchange assertions in `backend/tests/test_isp_import.py` and `backend/tests/test_isp_trade_import.py`.

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

- `holdings-import`: holdings must be classified by the sheet's section totals (azioni → EQUITY), not defaulted to ETF; Asset exchange must be the Borsa Italiana segment per asset class (MOT/ETFPLUS/MTA). (The main spec for this capability is still in flight in `add-intesa-sanpaolo-import`; this change carries the delta.)
- `trade-import`: trades must be classified by the execution venue (sede): MTA → EQUITY with exchange MTA, ETFP → ETF with exchange ETFPLUS, MOT → BOND with exchange MOT.

## Impact

- `backend/services/isp_portfolio_import.py` — section tracking in `parse_patrimonio`, `_section_asset_class()`, `exchange_for_asset_class()`, `_parse_holding_row(section=...)`, confirm exchange mapping.
- `backend/services/isp_trade_import.py` — sede-based classification in `parse_trade_block`, confirm exchange mapping.
- `backend/tests/test_isp_import.py`, `backend/tests/test_isp_trade_import.py` — new classification/exchange tests.
- No API or DB schema changes. Existing Asset rows imported before this fix keep their old class/exchange (re-import or a future repair script corrects them) — no retroactive migration in this change.
