# Proposal

## Why

ENEL, SNAM and UniCredit are shares, but they are stored as ETFs. The portfolio file classified them correctly; the trade PDFs imported on 2026-12-11 had a trading venue the importer does not recognise, so it guessed "ETF" and the guess replaced the correct type. Any other share will change the same way at its next trade.

Checking the consequences showed a second problem: Italian shares get no live price under either type, so all eight are valued at the 2026-12-01 snapshot price.

## What Changes

- Recognise Euronext Milan (`EXM`), the current name of the MTA, as a share venue.
- When the venue or sheet section is not recognised, treat the type as a guess: it is used for a new asset but never replaces the type or exchange of an existing one.
- Improve the guess: the amounts printed on the confirmation reveal bonds, and an Italian ISIN that is not a bond is a share, not an ETF.
- Save the trading venue with each imported trade, which the importer currently loses.
- Add a repair script, dry run by default, that restores shares stored as ETFs using the type recorded by the portfolio import. On the current database it matches exactly ENEL, SNAM and UniCredit.
- Price Italian shares from Borsa Italiana: live price, daily history and a stored daily close.
- Slow down the daily price task, which Borsa Italiana currently refuses in part with "too many requests" (HTTP 429).

The allocation chart, the AI advisor's portfolio summary and the tax report's type label all read the stored type, so they become correct without code changes. The tax rate (26%), quantities and cost basis do not change.

## Capabilities

### New Capabilities
- `equity-market-data`: live, historical and daily closing prices for Italian shares identified by ISIN.

### Modified Capabilities
- `trade-import`: venue recognition, handling of unrecognised venues, no overwriting by guesses, venue saved with the trade.
- `holdings-import`: same handling for unrecognised sheet sections, plus the one-off repair.
- `etf-market-data`: the daily refresh spaces out its requests and retries once when refused.

## Impact

- **Backend:** `services/isp_trade_import.py`, `services/isp_portfolio_import.py`, `shared/assets.py`, `routers/isp_import.py` (one new optional field), `services/market_data_service.py`, `workers/tasks/market_data_tasks.py`, new `scripts/repair_equity_assets.py`, `Makefile`.
- **Frontend:** the import panel's `IspHolding` type gains the new field; no visible change.
- **Data:** three rows in `assets` are corrected. No schema change or migration.
- **Visible effect:** the portfolio value will move when the shares switch from the 2026-12-01 price to the current one.
- **External services:** no new provider; more pages are read from Borsa Italiana, which is already in use.
- **Not covered:** BTP `IT0005388175`, for which neither Borsa Italiana nor btpfacile returned a price, and foreign shares.
