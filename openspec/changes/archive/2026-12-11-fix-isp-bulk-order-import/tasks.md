# Tasks

## 1. Parser fixes (backend/services/isp_trade_import.py)

- [x] 1.1 Join all pages before splitting on "Ordine :" in `split_trade_blocks` so blocks spanning a page boundary keep their PREZZO/TOTALE section
- [x] 1.2 Compute `import_hash` from ordine + execution details (executed_at, quantity, price_per_unit, net_amount); keep the ordine-only form as a legacy-hash helper
- [x] 1.3 Preview + confirm dedup: also match legacy ordine-only (account-scoped) hashes; in `confirm_trades`, add each inserted hash to the in-batch existing set so repeated identical blocks are skipped
- [x] 1.4 Add `COSTI INTERMEDIARIO` to the folded fee labels

## 2. Tests (backend/tests/test_isp_trade_import.py)

- [x] 2.1 Bulk-order blocks: distinct hashes per partial execution, stable on re-parse
- [x] 2.2 Page-spanning trade block keeps price/fees/net/settlement (synthetic two-page fixture)
- [x] 2.3 Confirm: intra-batch identical hashes save one row and skip the rest; legacy ordine-only hash in the existing set is detected as duplicate
- [x] 2.4 Full suite green (`make test`)

## 3. Wrap-up

- [x] 3.1 Validate + archive the OpenSpec change; append LOG.md WIP entry
