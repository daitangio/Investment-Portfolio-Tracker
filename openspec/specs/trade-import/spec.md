# trade-import Specification

## Purpose

Lets users import individual trade confirmations (BUY/SELL with ISIN, quantity, price, fees, execution date) from institution PDF documents into the portfolio engine, so FIFO cost basis, realized P&L, and Italian capital-gains calculations include those trades. Starts with Intesa Sanpaolo "CONFERMA OPERAZIONI IN TITOLI" PDFs, integrated into the broker "Add Portfolio" flow on /dashboard/transactions.

## Requirements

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

### Requirement: Map PDF fields to Transaction fields
The system SHALL map each parsed trade to a Transaction row: ACQUISTO maps to BUY, VENDITA maps to SELL, the ISIN from "Codice e descrizione Titolo" resolves to an Asset, "Eseguito per" (or "Valore nominale") is the quantity, "PREZZO" unit price is price_per_unit, "Data e ora di esecuzione" is transacted_at, "Data di regolamento" is settled_at, and "TOTALE" is net_amount.

#### Scenario: BUY maps to BUY transaction
- **WHEN** an ACQUISTO trade is imported
- **THEN** a Transaction with transaction_type="BUY", source="INTESA_TRADE", institution="intesa_sanpaolo" is persisted

#### Scenario: SELL maps to SELL transaction
- **WHEN** a VENDITA trade is imported
- **THEN** a Transaction with transaction_type="SELL" is persisted with quantity and price_per_unit set so the FIFO engine consumes lots

### Requirement: Normalize bond prices from % of nominal
The system SHALL divide bond price quotes (which are % of nominal, e.g. 100.000000 or 97.951000) by 100 so that quantity (nominal EUR) x price_per_unit = gross proceeds, consistent with the snapshot importer and the FIFO engine.

#### Scenario: BTP buy at 100% of nominal
- **WHEN** a BTP ACQUISTO with PREZZO 100.000000 and Valore nominale 3.000,000 EUR is parsed
- **THEN** price_per_unit is 1.0 and quantity is 3000

#### Scenario: BTP sell at 97.951% of nominal
- **WHEN** a BTP VENDITA with PREZZO 97.951000 and Valore nominale 5.000,000 EUR is parsed
- **THEN** price_per_unit is 0.97951 and quantity is 5000

#### Scenario: ETF price is per-unit, not normalized
- **WHEN** an ETF ACQUISTO with PREZZO 39.640000 is parsed
- **THEN** price_per_unit is 39.64 (no division by 100)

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

### Requirement: FX-enrich trades to EUR at execution date
The system SHALL populate fx_rate_to_eur, net_amount_eur, and price_per_unit_eur on each imported Transaction. For EUR-denominated trades the rate SHALL be 1.0; for non-EUR trades the rate SHALL be the native→EUR rate at the trade's execution date via FXService.

#### Scenario: Imported EUR trades carry EUR equivalents natively
- **WHEN** a PDF with EUR-denominated trades is imported
- **THEN** each persisted Transaction includes fx_rate_to_eur=1.0, net_amount_eur, and price_per_unit_eur equal to the native EUR values

#### Scenario: Non-EUR trades get historical EUR rates
- **WHEN** a trade in a non-EUR currency is imported
- **THEN** the Transaction stores the native→EUR rate at the execution date and the EUR-converted net_amount_eur and price_per_unit_eur

### Requirement: Trades tagged INTESA_TRADE are independent of snapshot
The system SHALL tag imported trades with source="INTESA_TRADE" so they are not deleted when a patrimonio snapshot is re-confirmed (which replaces only source="INTESA_SNAPSHOT" rows).

#### Scenario: Snapshot re-confirm does not delete trades
- **WHEN** trades are imported with source="INTESA_TRADE" and then a patrimonio.xlsx snapshot is confirmed for the same account
- **THEN** the INTESA_TRADE rows remain and only INTESA_SNAPSHOT rows are replaced

### Requirement: Single import endpoint for trade PDFs via broker flow
The system SHALL accept Intesa trade-confirmation PDFs through the existing broker import endpoint `POST /api/v1/transactions/import` with a `.pdf` file and `broker_hint="intesa_sanpaolo"`. The endpoint SHALL parse and persist all trades in one call (no separate preview/confirm step — dedup via import_hash makes re-imports idempotent) and return the standard `ImportResultResponse` with `imported`, `duplicates`, and `broker_detected="Intesa Sanpaolo"`.

#### Scenario: Upload PDF via broker endpoint imports directly
- **WHEN** a valid Intesa PDF is POSTed to /api/v1/transactions/import with broker_hint="intesa_sanpaolo"
- **THEN** all trades are persisted as Transaction rows and the response reports imported=N, duplicates=M, broker_detected="Intesa Sanpaolo"

#### Scenario: Non-PDF rejected with clear error
- **WHEN** a non-Intesa PDF is uploaded with broker_hint="intesa_sanpaolo"
- **THEN** the endpoint returns HTTP 422

### Requirement: Intesa Sanpaolo broker card in Add Portfolio
The system SHALL list "Intesa Sanpaolo" (country IT, currency EUR, file type PDF) in the broker grid of the "Add Portfolio" panel on `/dashboard/transactions`. Selecting it SHALL show export instructions and a dropzone accepting `.pdf` files.

#### Scenario: User selects Intesa from Add Portfolio
- **WHEN** the user clicks "Add Portfolio" on /dashboard/transactions and selects "Intesa Sanpaolo"
- **THEN** the panel shows PDF export instructions and a dropzone that accepts .pdf files

### Requirement: Account auto-created with EUR base currency
When no existing Intesa Sanpaolo account is found, the broker panel SHALL auto-create one with `institution_name="Intesa Sanpaolo"`, `account_type="BROKERAGE"`, `currency="EUR"` before importing.

#### Scenario: First import creates EUR account
- **WHEN** a user uploads an Intesa PDF and no account with institution "Intesa Sanpaolo" exists
- **THEN** a new BROKERAGE account with currency EUR is created and the trades are imported into it

#### Scenario: Existing Intesa account is reused
- **WHEN** a user uploads an Intesa PDF and an account with institution "Intesa Sanpaolo" already exists
- **THEN** the trades are imported into the existing account without creating a duplicate

### Requirement: Classify trades by execution venue (sede)
The system SHALL set each imported trade's asset_class from its "Sede di Esecuzione" venue: venues containing MOT, HMTF, TIT.STATO or BOND are BOND; venues containing MTA or AZION are EQUITY; venues containing ETF (e.g. "IT ETFP ETF") are ETF unless the trade description matches the ETC/ETN heuristic (a standalone "ETC" or "ETN" token, or a physically-backed product name such as "PHYSICAL"), in which case the class is ETC. If the venue is unrecognized, the bond-description prefix decides BOND, otherwise the trade defaults to ETF. Bond trades keep price normalized from % of nominal (/100); ETF, ETC and EQUITY trades keep the per-unit price.

#### Scenario: MTA equity trade classified as EQUITY
- **WHEN** a trade confirmation with "Sede di Esecuzione: IT MTA Azioni" for ISIN IT0003128367 (ENEL) at PREZZO 9,362000 is imported
- **THEN** the trade's asset_class is "EQUITY" and price_per_unit is 9.362 (per unit, not divided by 100)

#### Scenario: ETFPlus trade classified as ETF
- **WHEN** a trade confirmation with "Sede di Esecuzione: IT ETFP ETF" for ISIN IE00B1YZSC51 at PREZZO 39,640000 is imported and the description does not match the ETC/ETN heuristic
- **THEN** the trade's asset_class is "ETF" and price_per_unit is 39.64

#### Scenario: ETFPlus ETC trade classified as ETC
- **WHEN** a trade confirmation with "Sede di Esecuzione: IT ETFP ETF" for an Invesco Physical Gold ISIN whose description contains "PHYSICAL GOLD" is imported at PREZZO 95,120000
- **THEN** the trade's asset_class is "ETC" and price_per_unit is 95.12 (per unit, not divided by 100)

#### Scenario: MOT government bond classified as BOND
- **WHEN** a trade confirmation with "Sede di Esecuzione: IT MOT TIT.STATO CLEAN" for a BTP ISIN at PREZZO 100,000000 is imported
- **THEN** the trade's asset_class is "BOND" and price_per_unit is 1.0

### Requirement: Asset exchange set from the classified asset class
The system SHALL store the Borsa Italiana market segment on the created Asset as exchange: "MOT" for BOND, "ETFPLUS" for ETF and ETC, and "MTA" for EQUITY (and any other non-bond, non-ETF, non-ETC class).

#### Scenario: Equity trade creates an MTA asset
- **WHEN** an EQUITY trade for ISIN IT0003128367 is confirmed
- **THEN** the Asset row has asset_class="EQUITY" and exchange="MTA"

#### Scenario: ETF trade keeps the ETFPLUS exchange
- **WHEN** an ETF trade for ISIN IE00B1YZSC51 is confirmed
- **THEN** the Asset row has asset_class="ETF" and exchange="ETFPLUS"

#### Scenario: ETC trade also gets the ETFPLUS exchange
- **WHEN** an ETC trade for an Invesco Physical Gold ISIN is confirmed
- **THEN** the Asset row has asset_class="ETC" and exchange="ETFPLUS"

### Requirement: Re-imported trade corrects a stale asset classification
The system SHALL, when an Asset for the trade's ISIN already exists, update its asset_class and exchange to the values classified from the trade's venue when they differ; it SHALL NOT create a duplicate Asset, and SHALL NOT overwrite a non-null exchange with null.

#### Scenario: Re-imported MTA trade fixes a stale ETF asset
- **WHEN** an "IT MTA Azioni" trade for ISIN IT0003128367 is imported while the Asset for that ISIN still has asset_class="ETF", exchange="ETFPLUS"
- **THEN** the existing Asset row is updated to asset_class="EQUITY", exchange="MTA"

### Requirement: Trade import flags Italian government bonds
When an Intesa Sanpaolo trade-confirmation PDF is imported and the resolved asset is a BOND whose description matches Italian government bond naming (BTP, BOT, CCT, CCTeu, BTP Italia, BTP Valore, BTP Più, or equivalent Ministry-of-Economy retail/government issues), the system SHALL set `assets.is_government_bond = true` on the created or reused Asset. BOND assets whose description does not match SHALL get `is_government_bond = false`, and non-BOND assets SHALL be left unchanged.

#### Scenario: BTP buy sets the flag
- **WHEN** a "CONFERMA OPERAZIONI IN TITOLI" PDF for an ACQUISTO of ISIN IT0005622128 described as "BTP ..." is imported
- **THEN** the asset with ISIN IT0005622128 has `is_government_bond = true`

#### Scenario: Corporate bond does not set the flag
- **WHEN** a PDF for a corporate bond (description without government-bond markers) is imported
- **THEN** the asset has `is_government_bond = false`

#### Scenario: ETF import leaves the flag untouched
- **WHEN** an ETF trade is imported
- **THEN** the ETF asset's `is_government_bond` is unchanged (default false)
