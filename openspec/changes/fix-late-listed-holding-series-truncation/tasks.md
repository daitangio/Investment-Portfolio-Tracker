# Tasks

## 1. Series builder fix

- [ ] 1.1 In `backend/services/analytics_engine.py` `_build_portfolio_series`, backfill leading NaNs after the outer-join concat (`price_df = pd.concat(frames, axis=1).ffill().bfill()`) and verify with a quick manual check that a holding first priced mid-range no longer truncates the series start
- [ ] 1.2 In the same function, re-normalize weights over the symbols present in `price_df` (divide each included holding's market value by the sum of included market values instead of `total_market_value`) and verify the included weights sum to 1 when one holding has no price data
- [ ] 1.3 Add tests in `backend/tests/test_analytics_series.py` covering the two spec scenarios — late-listed holding does not truncate the series (3M vs 1Y ranges differ), and a history-less holding is excluded with re-normalized weights — and verify they fail before 1.1/1.2 and pass after via `cd backend && ../.venv/bin/python -m pytest tests/test_analytics_series.py -q`

## 2. End-to-end verification

- [ ] 2.1 Flush the `analytics:*:portfolio-value-history:*` Redis keys, then exercise `GET /api/v1/analytics/portfolio-value-history` with `period=1Y` and `period=3M` against the running stack and verify both responses now start near the capped period start (early January / mid-September) instead of the late-listed bond's listing date (late October)
- [ ] 2.2 Run the full backend suite (`make test`) and confirm no regressions
