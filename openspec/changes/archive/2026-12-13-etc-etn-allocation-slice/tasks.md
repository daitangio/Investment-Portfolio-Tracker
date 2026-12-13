# Tasks

## 1. Backend: ETC heuristic and classification

- [x] 1.1 Add `is_etc_description(name)` helper (word-boundary `ETC`/`ETN` tokens + `PHYSICAL` marker) to `backend/shared/assets.py` and update the `Asset.asset_class` comment in `backend/shared/models.py` to include `ETC`; verify with a small unit test covering "INVESCO PHYSICAL GOLD", "... ETC ...", "IWDA ETF" (negative)
- [x] 1.2 In `backend/services/isp_portfolio_import.py`, classify rows in the ETF/ETC/ETN section as `ETC` when `is_etc_description(description)` matches, and map `ETC` → `ETFPLUS` in `exchange_for_asset_class`; verify `pytest tests/test_isp_import.py -q` passes plus a new test for an ETC row (asset_class "ETC", per-unit price, exchange ETFPLUS)
- [x] 1.3 In `backend/services/isp_trade_import.py`, classify ETFPlus-venue trades as `ETC` when `is_etc_description(description)` matches (exchange stays ETFPLUS via the shared mapping); verify `pytest tests/test_isp_trade_import.py -q` passes plus a new test for an ETC trade

## 2. Backend: pricing and refresh treat ETC like ETF

- [x] 2.1 In `backend/services/market_data_service.py`, include `"ETC"` in the ETF/ISIN pricing branch (`asset_class in ("ETF", None)` at line ~294); verify with the existing market-data tests plus a case asserting an ETC asset gets the ETFPlus/ticker price without ÷100
- [x] 2.2 In `backend/workers/tasks/market_data_tasks.py`, add `"ETC"` to the daily-refresh asset query (`in_(("BOND", "ETF"))` at line ~51); verify the refreshed set includes active ETC assets

## 3. Backend: backfill script

- [x] 3.1 Add `backend/scripts/repair_etc_assets.py` (modeled on `repair_etf_tickers.py`) that sets `asset_class="ETC"` on existing `ETF` assets whose name matches `is_etc_description`, keeping exchange `ETFPLUS`; verify against a fake session/fixture that Invesco Physical Gold flips and a plain ETF does not, and that rerunning is a no-op

## 4. Frontend: label and type support

- [x] 4.1 In `frontend/src/app/dashboard/page.tsx`, map the `ETC` allocation key to the label `ETC/ETN` for the pie/legend; verify `make type-check` passes and the pie data for an ETC holding uses `ETC/ETN`
- [x] 4.2 Add `"ETC"` to the `AssetClass` union in `frontend/src/lib/hooks/useTrading.ts` and show an `ETC/ETN` badge in `HoldingsTable.tsx` / markets page where asset classes are displayed; verify `make type-check` passes
- [x] 4.3 Sort allocation pie + legend slices by percentage descending in `frontend/src/components/charts/AllocationPie.tsx`; verify `make type-check` passes and a sample payload orders ETF 55.5 > EQUITY 30 > ETC/ETN 10 > Cash 4.5

## 5. Verification

- [x] 5.1 Run the full backend suite (`make test`) and frontend type-check (`make type-check`); verify all green
- [x] 5.2 Confirm end-to-end behavior: an ETC holding appears as an `ETC/ETN` slice in the dashboard pie and under the `ETC` key in `/api/v1/analytics/allocation`, and still receives live ETFPlus pricing
