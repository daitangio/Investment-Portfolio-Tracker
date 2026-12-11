# Design

## Context

`isp_trade_import.py` parses one "Ordine :" block per trade. Bulk-order PDFs ("operazioni massive") emit one block per partial execution with the same ordine number and execution timestamp; the ordine-only `import_hash` therefore collides and the unique constraint on `transactions.import_hash` aborts the import with HTTP 500. `split_trade_blocks` also splits per page, so a block whose PREZZO/TOTALE section continues on the next page loses it (SNAM block parsed with `net_amount=0`).

## Goals / Non-Goals

**Goals:**
- Bulk-order PDFs import fully (every partial execution becomes its own row).
- Re-importing any previously imported PDF stays idempotent, including trades stored with the old ordine-only hash.
- Page-spanning trade blocks parse with their price/fee/total section.

**Non-Goals:**
- Changing the `transactions.import_hash` column, constraint, or API shape.
- Migrating already-stored hashes (legacy compatibility is handled at comparison time).
- Deduplicating across accounts (hashes stay account-scoped via `scoped_hash`).

## Decisions

- **Hash payload**: `sha256("INTESA_TRADE|{ordine}|{executed_at}|{quantity}|{price_per_unit}|{net_amount}")`. The fields are printed on every confirmation and distinguish partial executions (quantities/totals differ); they are deterministic, so re-imports reproduce the same hash. Alternative rejected: per-document occurrence index — not stable across different PDFs containing the same trade, so it would break cross-PDF dedup.
- **Legacy compatibility**: preview and confirm also compare against `scoped_hash(account_id, sha256("INTESA_TRADE|{ordine}"))` — the pre-change stored form — so re-importing a confirmation saved earlier is still flagged/skipped as a duplicate.
- **Intra-batch dedup**: `confirm_trades` adds each inserted hash to its in-memory existing set, so a byte-identical repeated block is skipped instead of crashing on the constraint.
- **Block splitting**: join all pages with newlines before splitting on `Ordine :`. Every trade block starts with the marker, so continuations attach to the right block; page-header noise inside a block is ignored by the label-driven parser.
- **Fee folding**: add `COSTI INTERMEDIARIO` to `FEE_LABELS` (prefix match, same as the existing labels). Operazioni-massive confirmations print intermediary costs under this label where the sample PDFs print `COSTI DI ESECUZIONE`; without it the folded fees understate the true costs and break the `qty*price ± fees == TOTALE` invariant.

## Risks / Trade-offs

- Two byte-identical executions inside one PDF (same ordine, qty, price, total, timestamp) collapse into one row — indistinguishable by content, and under-counting is safer than the previous hard failure.
- Trailing-zero formatting differences (e.g. `12.000` vs `12.00`) would change the hash; the parser always derives the values from the same printed lines, so this only matters if Intesa re-issues a confirmation with reformatted numbers.
