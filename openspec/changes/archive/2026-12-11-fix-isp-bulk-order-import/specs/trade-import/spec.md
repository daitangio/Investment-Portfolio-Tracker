## RENAMED Requirements

- FROM: `### Requirement: Deduplicate trades by order number`
- TO: `### Requirement: Deduplicate trades by execution`

## MODIFIED Requirements

### Requirement: Parse Intesa trade-confirmation PDFs
The system SHALL accept a single Intesa Sanpaolo "CONFERMA OPERAZIONI IN TITOLI" PDF (multi-page PDFs contain multiple trades, and several trade blocks may share one page) and extract each trade block delimited by an "Ordine :" line, joining all pages first so that a block interrupted by a page break keeps its price and total section.

#### Scenario: ETF buy on single-page PDF
- **WHEN** a PDF containing one ACQUISTO of 25 units of ISIN IE00B1YZSC51 at EUR 39.64 is uploaded
- **THEN** the import result reports 1 imported transaction with type BUY, ISIN IE00B1YZSC51, quantity 25, price_per_unit 39.64, currency EUR

#### Scenario: Multi-page PDF with two trades
- **WHEN** a two-page PDF containing one ACQUISTO (ETF) and one VENDITA (BTP) is uploaded
- **THEN** the import result reports 2 imported transactions, one BUY and one SELL, each parsed from its own page

#### Scenario: Trade block spanning two pages parses with its totals
- **WHEN** a trade's "Ordine :" block starts on one page and its PREZZO/TOTALE section is printed on the next page
- **THEN** the trade is parsed as one trade with its unit price, fees, net total, and settlement date taken from the continuation page

#### Scenario: Non-Intesa PDF rejected
- **WHEN** a PDF without the "CONFERMA OPERAZIONI IN TITOLI" marker is uploaded
- **THEN** the import endpoint returns HTTP 422 with a descriptive error

### Requirement: Deduplicate trades by execution
The system SHALL compute each trade's import_hash from the "Ordine" number plus the execution details (execution timestamp, quantity, unit price, and TOTALE), so that re-uploading the same PDF does not create duplicate Transaction rows while distinct partial executions of one bulk order (same "Ordine" number) each get their own row. Trades previously imported with the earlier ordine-only hash SHALL still be recognized as duplicates.

#### Scenario: Re-import same PDF skips duplicates
- **WHEN** the same PDF is imported twice into the same account
- **THEN** the second import reports all trades as duplicates and inserts zero new rows

#### Scenario: Bulk order with multiple partial executions imports all rows
- **WHEN** a PDF contains three confirmation blocks of one bulk order (same ordine number) for executions of 6, 12, and 236 units of the same ISIN
- **THEN** all three trades are imported as distinct Transaction rows with distinct import hashes and the import succeeds

#### Scenario: Same order in different PDFs deduplicates
- **WHEN** two different PDFs both contain the same execution (same order number, timestamp, quantity, price, and total)
- **THEN** only one Transaction with that import_hash exists after both are imported

#### Scenario: Legacy ordine-only hash still deduplicates
- **WHEN** a trade was previously imported with an import_hash computed from the order number alone and its PDF is imported again
- **THEN** the trade is reported as a duplicate and zero new rows are inserted

#### Scenario: Identical confirmation repeated in one PDF
- **WHEN** the same PDF contains the same execution confirmation block twice, byte for byte
- **THEN** one Transaction is imported and the second occurrence is reported as a duplicate

### Requirement: Fold all fee-like line items into fees
The system SHALL sum COMMISSIONI BANCA, SPESE CONFERMA OPERAZIONI IN TITOLI, COSTI DI ESECUZIONE, COSTI INTERMEDIARIO, RATEO LORDO, and IMPOSTA SUL RATEO LORDO (with their printed signs) into the Transaction fees field, and use TOTALE as net_amount.

#### Scenario: ETF buy with multiple fee lines
- **WHEN** an ACQUISTO with COMMISSIONI BANCA 3.50, SPESE 0.50, COSTI DI ESECUZIONE 2.50, TOTALE 997.50 is parsed
- **THEN** fees = 6.50 and net_amount = 997.50

#### Scenario: Bond sell with rateo and imposta folded in
- **WHEN** a VENDITA with RATEO LORDO +52.02, IMPOSTA SUL RATEO -6.50, COMMISSIONI BANCA -10.28, SPESE -0.50, COSTI -3.00, TOTALE 4.929,29 is parsed
- **THEN** the folded fee sum is 31.74 and net_amount = 4929.29

#### Scenario: Confirmation with intermediary costs folded in
- **WHEN** an ACQUISTO with gross 1.952,00, COMMISSIONI BANCA 1.95, COSTI INTERMEDIARIO 2.25, TOTALE 1.956,20 is parsed
- **THEN** fees = 4.20 and net_amount = 1956.20, so quantity x price + fees equals TOTALE
