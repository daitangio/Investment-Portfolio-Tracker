# Design

## Context

See proposal.md for the motivation. Facts that shape the approach, checked on 2026-12-24:

- Both Intesa importers end in "otherwise ETF" and call `get_or_create_asset_by_isin`, which overwrites the type and exchange of an existing asset. That overwrite is intentional: an earlier fix relies on it to correct old mistakes.
- The three snapshot transactions still hold `raw_data.asset_class = "EQUITY"`; the trades hold `"ETF"` and no venue. `IspTradePreviewItem` has no `sede` field, so the venue read from the PDF is dropped before saving. The actual venue text of those PDFs is therefore unknown, and `EXM` is an assumption. The three sample PDFs contain no shares.
- Yahoo answers 429 from this installation and Polygon answers 403 or 429 for these ISINs, so `portfolio_engine` uses the newest stored price, dated 2026-12-01.
- `/borsa/azioni/scheda/{ISIN}-MTAA.html` returned prices for ENEL and SNAM that the existing `_parse_borsa_last_price` reads correctly. For a bond, an ETF, a foreign share and an invalid ISIN it answers 301, which the client does not follow.
- The chart service already used for bonds returned daily closes up to 2026-12-23 for all eight shares. `_borsa_italiana_history` always applies the bond conversion, which would turn 10.078 into 0.10078.

## Goals / Non-Goals

**Goals:**
- A guess can never damage a type that is already known.
- One shared rule for guessing, used by both importers.
- Reuse the existing Borsa Italiana parsing and chart code for shares.

**Non-Goals:**
- Editing an asset's type in the interface.
- Resolving Yahoo tickers for shares, or changing the TradingView chart.
- Filling in closes missed since 2026-11-22; history charts read the chart service directly.
- Fixing the missing price of `IT0005388175`, or foreign shares.

## Decisions

**1. Mark guesses instead of removing the overwrite.** Parsed trades and holdings carry `class_is_guess` (default `False`), and `get_or_create_asset_by_isin` skips the type and exchange update when it is set. Dropping the overwrite altogether would undo the earlier fix that corrects old rows. Rejecting trades with an unknown venue would lose valid data over a label.

**2. One helper, `guess_asset_class(isin, description)`, in `shared/assets.py`.** It returns EQUITY for `IT` ISINs and otherwise ETC or ETF. Bonds are decided before it is called. The ETFs in the portfolio have Irish or Luxembourg ISINs, so the country is a better signal than a fixed default. A wrong guess only affects a new asset, and the next import with a recognised venue or section corrects it.

**3. Detect bonds from the printed amounts.** When the venue is unrecognised and there is no bond prefix, compare `quantity × price` and `quantity × price / 100` with the total on the PREZZO line, as the portfolio importer already does with the fiscal value. This is evidence, not a guess, and it prevents a corporate bond from being saved at 100 times its price. If the total is missing, the check is skipped.

**4. Match venues as words.** `EXM` and `EURONEXT MILAN` are matched with word boundaries, after the bond and ETF checks. Plain `EURONEXT` is not enough, because other Euronext markets also use it.

**5. Send the guess mark through the preview.** The portfolio import sends holdings to the browser and receives them back, so `IspHoldingResponse` gains the optional field. The panel already returns the holdings unchanged; only its type definition needs the field.

**6. Repair from recorded evidence.** The script selects ETF assets whose newest `INTESA_SNAPSHOT` transaction recorded EQUITY, which only a "Totale Azioni" section could produce when those rows were imported. It must skip records marked as guesses. Matching names or Italian ISINs would be guessing again, and an Alembic migration would run without the user seeing the list. It follows `repair_etc_assets.py` and gets `make repair-equity-assets` (`APPLY=1` to commit). Applying clears the cache of users with transactions in those assets.

**7. Two sources for share prices, both already in use.** The share page gives the live price. The chart service gives history and the daily close, because its entries carry a trading date, while the share page has no labelled close. `_borsa_italiana_page` gains a share segment and `_borsa_italiana_history` takes the asset class so that only bonds are converted. Both apply only to EUR assets with an `IT` ISIN and type EQUITY.

**8. Pause and one retry in the daily task only.** The task sleeps one second between assets and retries a 429 once after a few seconds, using `Retry-After` when it is present and at most 30 seconds. Live pricing keeps its current behaviour, so pages do not become slower. With about 40 assets the task takes one to two minutes instead of 12 seconds, which is acceptable for a daily job.

## Risks / Trade-offs

- [The real venue may not be `EXM`] → Decisions 1 and 2 give the right result for any venue text, and it is now recorded and logged.
- [An Italian-domiciled fund on an unrecognised venue would be guessed as a share] → It affects new assets only and is corrected by the next recognised import.
- [Borsa Italiana may change its pages or keep refusing requests] → Existing fallbacks stay in place, and a stored daily close is far newer than the last snapshot.
- [The portfolio value changes on the day this is installed] → Expected; the README and the final check say so.
- [`improve-backend-reliability` also changes `MarketDataService`] → The two do not depend on each other. Whichever comes second must keep the other's tests passing, and its limit of 6 parallel holdings also covers share pages.

## Migration Plan

1. Back up the database and install the code. No schema change is needed.
2. Run `make repair-equity-assets`, check the list, then run it with `APPLY=1`.
3. Restart `celery-worker`, which does not reload code by itself.

Rollback: restore the previous code. Corrected assets can stay as they are, because EQUITY/MTA is already a valid state for the old code.
