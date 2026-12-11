# Proposal

## Why

Importing an Intesa Sanpaolo bulk-order PDF ("operazioni massive", e.g. `20261207-operazioni-massive.pdf`) fails with HTTP 500 and a `transactions_import_hash_key` unique-constraint violation. Bulk orders are confirmed as one "Ordine :" block per partial execution, all sharing the same ordine number and execution timestamp, so the ordine-only `import_hash` collides and the second insert in the same batch crashes. The same PDFs also exposed a second parser bug: a trade block that continues on the next page (PREZZO/TOTALE section on the following page) is cut at the page boundary and imports with `net_amount=0`.

## What Changes

- `import_hash` for `INTESA_TRADE` rows is derived from the ordine number **plus** the execution details (execution timestamp, quantity, unit price, total), so each partial execution of a bulk order is distinct while re-importing the same PDF stays idempotent.
- Dedup checks (preview + confirm) also recognize the legacy ordine-only hashes already stored in the database, so previously imported confirmations are still detected as duplicates.
- `confirm_trades` skips a trade whose hash was already inserted earlier in the same batch (prevents the unique-constraint 500 for identical repeated rows).
- `split_trade_blocks` joins all pages before splitting on "Ordine :", so a trade block spanning a page boundary keeps its price/TOTALE section.
- `COSTI INTERMEDIARIO` lines (the intermediary-cost label used in operazioni-massive confirmations, alongside the sample PDFs' `COSTI DI ESECUZIONE`) are folded into fees so the `qty*price ± fees == TOTALE` invariant holds for this document format.

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

- `trade-import`: "Deduplicate trades by order number" requirement is amended — dedup key is per execution, not per ordine, with legacy-hash compatibility; "Parse Intesa trade-confirmation PDFs" requirement is amended — trade blocks are delimited across the whole document, not per page, so a block may span a page boundary; "Fold all fee-like line items into fees" requirement is amended — COSTI INTERMEDIARIO joins the folded labels.

## Impact

- `backend/services/isp_trade_import.py` (hash computation, block splitting, preview/confirm dedup).
- `backend/tests/test_isp_trade_import.py` (regression tests for bulk orders, page-spanning blocks, intra-batch dedup).
- No API, model, or frontend changes; `ImportResultResponse` shape unchanged.
