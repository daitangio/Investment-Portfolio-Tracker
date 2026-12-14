# holdings-import Specification

## Purpose
Lets users import portfolio holdings snapshots (current positions plus cash) exported by external institutions, starting with Intesa Sanpaolo's "patrimonio" Excel file, so those positions appear in the portfolio with correct cost basis and FX conversion.

## Requirements

### Requirement: Intesa Sanpaolo patrimoine file detection
The system SHALL detect an Intesa Sanpaolo patrimoine.xlsx upload by its structure (repeated "Descrizione"/"ISIN"/"Quantità" header rows and a "Controvalore" column) and parse it without requiring a broker hint.

#### Scenario: Sample file is detected
- **WHEN** the file `docs/intesa-sample/patrimonio.xlsx` is uploaded
- **THEN** the importer identifies it as Intesa Sanpaolo and returns a preview instead of an error

#### Scenario: Non-Intesa file is rejected
- **WHEN** an unrelated Excel file is uploaded to the Intesa endpoint
- **THEN** the system responds with a 422 error explaining the expected structure

### Requirement: Italian-locale cell parsing
The system SHALL parse Italian-locale text cells: "." as thousands separator, "," as decimal separator, and trailing " €" / " %" suffixes, in every numeric column.

#### Scenario: Bond row values parse
- **WHEN** a row contains Quantità "10.000", Prezzo medio fiscale "101,039081 €" and Controvalore "9.955,00"
- **THEN** the parsed values are 10000, 101.039081 and 9955.00 as decimals

### Requirement: Multi-section layout handling
The system SHALL walk the sheet section by section, skipping title rows, repeated header rows, blank rows and "Totale ..." section totals, and SHALL treat the "Liquidità"/"Saldo" rows at the bottom as the cash position.

#### Scenario: Sample file sections
- **WHEN** parsing the sample file
- **THEN** exactly 8 holdings are extracted (6 BTP bonds + 2 ETFs) and one cash amount of 10595.12 EUR

### Requirement: Bond versus per-unit price semantics
The system SHALL distinguish Italian government bonds (quantity = nominal EUR, price quoted as % of nominal) from ETFs (quantity = units, price = EUR per unit), using the row's own figures: if quantity × price / 100 equals the fiscal carrying value the row is a bond, otherwise per-unit.

#### Scenario: Bond price normalized to EUR per EUR
- **WHEN** a BTP row has quantity 10000 and fiscal price 101.039081 (% of nominal)
- **THEN** the stored price_per_unit is 1.01039081 so that quantity × price_per_unit = 10103.9081 EUR

#### Scenario: ETF price kept per unit
- **WHEN** an ETF row has quantity 295 and fiscal price 39.274983 EUR
- **THEN** the stored price_per_unit is 39.274983

### Requirement: Asset creation keyed by ISIN
The system SHALL create or reuse one Asset per ISIN with symbol = ISIN, isin = ISIN, name = Descrizione, currency = "EUR", and the asset_class / exchange classified from the import (section-based classification and Borsa Italiana segment mapping are specified separately).

#### Scenario: Re-import reuses assets
- **WHEN** the same ISIN appears in two imports
- **THEN** no duplicate Asset row is created

### Requirement: Snapshot becomes opening-balance transactions
The system SHALL represent each holding as one TRANSFER_IN transaction with quantity and price_per_unit = average fiscal price, currency EUR, and the user-selected as-of date as transacted_at, and the cash section as one DEPOSIT; all rows carry source = "INTESA_SNAPSHOT" and an import_hash for dedup.

#### Scenario: Sample import produces expected rows
- **WHEN** the sample file is confirmed with as-of date D
- **THEN** 8 TRANSFER_IN transactions plus 1 DEPOSIT are persisted, all dated D, all in EUR with source "INTESA_SNAPSHOT"

### Requirement: Snapshot replace semantics
The system SHALL, on confirm, delete all existing transactions with source = "INTESA_SNAPSHOT" for the target account before inserting the new snapshot, so re-importing a newer patrimoine file never double-counts positions.

#### Scenario: Second import replaces the first
- **WHEN** a snapshot is confirmed for an account that already has INTESA_SNAPSHOT rows
- **THEN** the old snapshot rows are removed and only the new snapshot remains

### Requirement: FX enrichment to the EUR reporting base
The system SHALL enrich every imported row with fx_rate_to_eur, net_amount_eur and price_per_unit_eur via the FXService EUR pivot (rate 1.0 for EUR-native rows).

#### Scenario: FX fields populated
- **WHEN** an imported EUR TRANSFER_IN is persisted
- **THEN** fx_rate_to_eur is non-null (1.0 for EUR-native rows) and net_amount_eur = net_amount × fx_rate_to_eur

### Requirement: Preview and confirm endpoints
The system SHALL expose POST /api/v1/isp-import/upload (parse + FX-enrich + preview, no persistence) and POST /api/v1/isp-import/confirm (validate account, replace old snapshot, persist selected rows) returning saved/skipped counts.

#### Scenario: Upload returns preview
- **WHEN** a valid file is posted to /api/v1/isp-import/upload with an as_of date
- **THEN** the response lists all holdings with ISIN, quantity, cost basis, market value, currency and import_hash, and persists nothing

#### Scenario: Confirm persists and dedups
- **WHEN** /api/v1/isp-import/confirm is called twice with the same import_hashes
- **THEN** the first call saves the rows and the second skips them as duplicates

### Requirement: Frontend import panel
The system SHALL provide a dedicated panel on the dashboard import page with a file picker, as-of date picker (default today), destination account selector, and a holdings preview table (ISIN, description, quantity, cost basis, market value, EUR value) with per-row selection and a confirm button.

#### Scenario: Panel flow
- **WHEN** the user uploads a patrimonio file in the Intesa panel, picks a date and an account, and confirms
- **THEN** the holdings are saved to that account dated as picked and the UI shows the saved count

### Requirement: Destination account defaults to Intesa Sanpaolo, auto-created if missing
The system SHALL default the panel's destination-account selector to the existing account whose institution or name is "Intesa Sanpaolo"; when no such account exists, the selector SHALL offer a "＋ Intesa Sanpaolo (new account, EUR)" option, and selecting it SHALL create the account (name/institution "Intesa Sanpaolo", account_type BROKERAGE, currency EUR) via POST /portfolio/accounts on upload/confirm and use the new account id for the import.

#### Scenario: No Intesa account exists
- **WHEN** the user opens the Intesa panel and no account has institution/name "Intesa Sanpaolo"
- **THEN** the selector defaults to the "new account" option, and uploading a file creates the Intesa Sanpaolo EUR brokerage account and imports into it

#### Scenario: Intesa account already exists
- **WHEN** an account with institution "Intesa Sanpaolo" exists
- **THEN** the selector defaults to that account and no new account is created

### Requirement: Success message after import
The system SHALL display a success message in the Intesa import panel immediately after a successful confirm, reporting how many rows were saved, how many duplicates were skipped, and how many stale snapshot positions were removed, together with a note that the imported lots are dated at the chosen as-of date. The message SHALL remain visible until the user starts another import.

#### Scenario: Successful import shows a summary message
- **WHEN** /api/v1/isp-import/confirm succeeds and returns saved / skipped_duplicates / deleted_stale counts
- **THEN** the panel shows "Snapshot imported: N rows saved" (plus skipped/stale counts when non-zero), the as-of note, and an "Import another file" action

#### Scenario: Re-import reports replaced positions
- **WHEN** a confirm replaces a previous snapshot (deleted_stale > 0)
- **THEN** the success message also states how many stale positions were removed

#### Scenario: All-duplicate confirm still gives feedback
- **WHEN** confirm returns saved = 0 with skipped_duplicates > 0
- **THEN** the panel still shows the feedback message ("0 rows saved · N duplicates skipped") instead of staying silent

### Requirement: Classify holdings by sheet section total
The system SHALL classify each holding block by the "Totale ..." section-total row that closes it, using word-boundary matches (so "Obbligazioni" does not read as "Azioni"): "Azioni" → EQUITY, "Titoli di stato"/"Obbligazioni" → BOND, "ETF"/"ETC"/"ETN" → ETF unless the row's own description matches the ETC/ETN heuristic (a standalone "ETC" or "ETN" token, or a physically-backed product name such as "PHYSICAL"), in which case the class is ETC. Bond %-of-nominal price normalization applies to BOND rows regardless of section; EQUITY, ETF and ETC rows keep per-unit prices.

#### Scenario: Azioni section holdings become EQUITY
- **WHEN** a patrimonio sheet contains a "Totale Azioni" section with ENEL (ISIN IT0003128367, quantity 1.000, fiscal price 6,245266 €, fiscal value 6.245,27) above the total
- **THEN** the holding's asset_class is "EQUITY" with price_per_unit 6.245266 (per unit, not divided by 100)

#### Scenario: Titoli di stato section stays BOND
- **WHEN** a "Totale Titoli di stato" section holds a BTP row (quantity 10.000, fiscal price 101,039081, fiscal value 10.103,91)
- **THEN** the holding's asset_class is "BOND" with price_per_unit 1.01039081

#### Scenario: ETF and ETC/ETN sections stay ETF
- **WHEN** "Totale ETF" and "Totale ETC/ETN" sections hold fund rows whose descriptions do not match the ETC/ETN heuristic (e.g. IE00B1YZSC51, IE00B579F325)
- **THEN** those holdings keep asset_class "ETF" with per-unit prices

#### Scenario: ETC row in the ETF/ETC/ETN section becomes ETC
- **WHEN** a "Totale ETF/ETC/ETN" section holds a row whose description matches the ETC/ETN heuristic (e.g. "INVESCO PHYSICAL GOLD ...", ISIN IE00B4NDSA12)
- **THEN** the holding's asset_class is "ETC" with the per-unit price unchanged (not divided by 100)

### Requirement: Fall back to per-row heuristics without a recognized section
The system SHALL classify a holding whose section total matches none of the known patterns (or that has no section total) by the per-row heuristic: fiscal-value bond check, then bond description prefix, otherwise ETF.

#### Scenario: Unrecognized section falls back to the row heuristic
- **WHEN** a holding appears under a section total that matches none of the known patterns
- **THEN** its class is decided by the fiscal-value bond check and bond description prefix, defaulting to ETF as before

### Requirement: Asset exchange set from the classified asset class
The system SHALL store the Borsa Italiana market segment on each snapshot-created Asset as exchange: "MOT" for BOND, "ETFPLUS" for ETF and ETC, and "MTA" for EQUITY (and any other non-bond, non-ETF, non-ETC class).

#### Scenario: Equity holding creates an MTA asset
- **WHEN** a snapshot holding classified EQUITY (ISIN IT0003128367) is confirmed
- **THEN** the Asset row has asset_class="EQUITY" and exchange="MTA"

#### Scenario: Bond and ETF holdings keep their segments
- **WHEN** BOND and ETF holdings are confirmed from the same snapshot
- **THEN** their Asset rows have exchange "MOT" and "ETFPLUS" respectively

#### Scenario: ETC holdings also get the ETFPLUS segment
- **WHEN** an ETC holding (e.g. Invesco Physical Gold) is confirmed from a snapshot
- **THEN** its Asset row has asset_class="ETC" and exchange="ETFPLUS"

### Requirement: Re-import corrects a stale asset classification
The system SHALL, when an Asset for the ISIN already exists, update its asset_class and exchange to the freshly imported values when they differ (a holding previously imported as ETF/ETFPLUS becomes EQUITY/MTA on re-import); it SHALL NOT create a duplicate Asset, and SHALL NOT overwrite a non-null exchange with null.

#### Scenario: Re-imported ENEL asset corrected in place
- **WHEN** a snapshot with ENEL (IT0003128367) classified EQUITY/MTA is confirmed for an account whose Asset IT0003128367 still has asset_class="ETF", exchange="ETFPLUS"
- **THEN** the existing Asset row is updated to asset_class="EQUITY", exchange="MTA" and no new Asset row is created

### Requirement: Confirm endpoint returns the import counts
The system SHALL respond to POST /api/v1/isp-import/confirm with a JSON body containing saved, skipped_duplicates and deleted_stale counts (HTTP 200); it SHALL NOT return an empty body (which FastAPI rejects with a 500 ResponseValidationError).

#### Scenario: Successful confirm returns counts
- **WHEN** a confirm request with one approved holding is posted for an existing account
- **THEN** the response is HTTP 200 with {"saved": 1, "skipped_duplicates": 0, "deleted_stale": 0}

### Requirement: One-off backfill reclassifies existing ETC assets
The system SHALL provide a runnable backfill script that updates existing Asset rows whose asset_class is "ETF" and whose name matches the ETC/ETN heuristic to asset_class "ETC" (keeping exchange "ETFPLUS"), leaving all other assets untouched.

#### Scenario: Backfill reclassifies Invesco Physical Gold
- **WHEN** the backfill script runs against a database containing an ETF asset named "INVESCO PHYSICAL GOLD" and an ETF asset named "IWDA" (an equity ETF)
- **THEN** only the Invesco asset is updated to asset_class "ETC"; the IWDA asset keeps "ETF"

### Requirement: Snapshot import flags Italian government bonds
When an Intesa Sanpaolo patrimonio snapshot row is classified as a BOND and its description matches Italian government bond naming (BTP, BOT, CCT, CCTeu, BTP Italia, BTP Valore, BTP Più, or equivalent), the system SHALL set `assets.is_government_bond = true` on the created or reused Asset. Non-matching BOND rows SHALL get `is_government_bond = false`; non-BOND rows SHALL be left unchanged.

#### Scenario: BTP holding in patrimonio sets the flag
- **WHEN** a patrimonio.xlsx containing a "BTP TF 3,85% 01SET31" row is confirmed
- **THEN** the asset for that row's ISIN has `is_government_bond = true`

#### Scenario: Existing flag is updated on re-import
- **WHEN** a patrimonio row for an asset previously flagged `is_government_bond = true` is re-confirmed with a matching description
- **THEN** the flag remains true; a corporate bond row re-confirmed sets it false only when the description no longer matches
