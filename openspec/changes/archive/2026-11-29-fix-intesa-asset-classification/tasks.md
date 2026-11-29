# Tasks

Implementation is already applied in the working tree (see LOG.md 2026-11-29 entry); these tasks record what was done and remain as the apply checklist.

- [x] 1.1 Add `exchange_for_asset_class()` (BOND→MOT, ETF→ETFPLUS, else→MTA) and `_section_asset_class()` (word-boundary section mapping: Azioni→EQUITY, ETF/ETC/ETN→ETF, Titoli di stato/Obbligazioni→BOND) in `backend/services/isp_portfolio_import.py`
- [x] 1.2 Track "Totale ..." section totals in `parse_patrimonio` and pass the section into `_parse_holding_row`; section class overrides the heuristic, BOND sections force %-of-nominal normalization
- [x] 1.3 Use `exchange_for_asset_class()` in `confirm_snapshot` when creating assets
- [x] 2.1 Classify trades by "Sede di Esecuzione" in `isp_trade_import.parse_trade_block` (MOT/HMTF/TIT.STATO/BOND→BOND, ETF→ETF, MTA/AZION→EQUITY, description-prefix fallback, default ETF)
- [x] 2.2 Use `exchange_for_asset_class()` in `confirm_trades`
- [x] 3.1 Tests: `SectionClassificationTests` (synthetic multi-section sheet incl. ENEL under "Totale Azioni", section/exchange mapping) and EQUITY-confirm test asserting exchange=MTA + ticker resolution in `backend/tests/test_isp_import.py`
- [x] 3.2 Tests: venue classification (`IT MTA Azioni`→EQUITY per-unit, `IT ETFP ETF`→ETF, `IT MOT`→BOND /100) and EQUITY-confirm exchange=MTA in `backend/tests/test_isp_trade_import.py`
- [x] 3.3 Run backend suite: ISP/borsa/ETF tests pass (105); full suite 188 passed with only the pre-existing archived-fixture failures in test_borsa_history/test_btpfacile; verify real `patrimonio-GG20261123.xlsx` classifies ENEL et al. as EQUITY/MTA
- [x] 3.4 Fix re-import not correcting stale assets: `get_or_create_asset_by_isin` now updates asset_class/exchange on an existing ISIN row when the fresh import differs (never nulls a non-null exchange) — `backend/shared/assets.py`
- [x] 3.5 Tests: `IsinAssetResolutionTests` (create/reuse/update/no-null-wipe) in `test_asset_resolution.py` + confirm-level stale-asset correction test in `test_isp_import.py`
- [x] 3.6 Fix POST /isp-import/confirm 500 (ResponseValidationError, input None): `confirm_patrimonio` in `backend/routers/isp_import.py` discarded `confirm_snapshot`'s result and returned nothing — now returns `IspConfirmResponse(saved, skipped_duplicates, deleted_stale)`; regression test `test_confirm_returns_saved_counts` in `test_isp_import.py`
- [x] 4.1 Append WIP entry to LOG.md
