# Tasks

## 1. Classification

- [x] 1.1 Add `guess_asset_class` to `shared/assets.py` and a `class_is_guess` argument to `get_or_create_asset_by_isin` that leaves the type and exchange of an existing asset unchanged; verify tests in `test_asset_resolution.py` cover new and existing assets, and that the existing "re-import corrects a stale class" test still passes.
- [x] 1.2 In `isp_trade_import.py`, recognise `EXM` and `EURONEXT MILAN`, detect bonds from the printed amounts, and use the shared guess otherwise; verify tests cover every scenario of the modified trade requirement, and that the three sample PDFs give the same trades as before.
- [x] 1.3 Carry the venue and guess mark through to `raw_data` and log unrecognised venues; verify a test imports a trade from parsing to saving and finds the venue text in the saved row.
- [x] 1.4 Apply the shared guess to unrecognised sections in `isp_portfolio_import.py` and pass the mark through `routers/isp_import.py` and the `IspHolding` type; verify tests cover preview, confirm, and a confirm request without the field, and that `make type-check` passes.
- [x] 1.5 Add a regression test for the original fault: import a snapshot with ENEL as EQUITY, then a trade with an unknown venue; verify the asset stays EQUITY/MTA, and that the test fails with the old behaviour.

## 2. Repair of existing data

- [x] 2.1 Add `scripts/repair_equity_assets.py` and `make repair-equity-assets`; verify tests cover the dry run, apply, a second run, unrelated ETFs, records marked as guesses, and clearing the cache.
- [x] 2.2 Document the repair and its visible effects in `README.md`; verify the documented commands run as written on a disposable copy of the database, and that the dry run lists exactly ENEL, SNAM and UniCredit.

## 3. Share prices

- [x] 3.1 Add the Borsa Italiana share page as first source for live prices of Italian shares; verify tests with a saved page cover the per-unit price, a redirect, a refusal and a missing price, and that USD and AUD shares never request it.
- [x] 3.2 Read share history from the chart service without the bond conversion; verify tests show 10.078 for a share and the unchanged conversion for a bond.
- [x] 3.3 Store the daily close of Italian shares in the daily task; verify tests cover the trading date, a repeated run, and an entry for today before and after 18:00 Italian time.
- [x] 3.4 Add the pause and single retry to the daily task; verify tests with a fake clock cover one refusal, two refusals and continuing with the remaining assets, without real waiting.

## 4. Integration checks

- [x] 4.1 Run `make test`, `make type-check` and `openspec validate fix-equity-classification --strict`; verify all pass.
- [x] 4.2 On a disposable copy of the database, apply the repair and run the daily task through the worker; verify all eight shares have a recent close, and record in `LOG.md` which assets are still without a price and how many requests were refused.
- [x] 4.3 On the same copy, compare before and after; verify the allocation, the advisor's portfolio summary and the tax report show the three shares as EQUITY, while quantities, cost basis and tax amounts are identical.
- [x] 4.4 Human task: back up the real database, run the repair, restart `celery-worker`, and confirm that the allocation chart and share prices look right before committing.
- [ ] 4.5 Human task: import the next trade PDF that contains a share and check that its type stays EQUITY; if a 7 December PDF is still available, note its "Sede di Esecuzione" text in `LOG.md`.
