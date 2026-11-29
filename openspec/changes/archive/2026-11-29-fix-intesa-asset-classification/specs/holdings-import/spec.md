# Spec Delta

## Purpose

Lets users import an Intesa Sanpaolo patrimonio (holdings snapshot) Excel file and have each holding classified by its true instrument type — equities (azioni), government bonds, ETFs/ETCs — so assets, exchange segments and pricing paths match the instrument.

## ADDED Requirements

### Requirement: Classify holdings by sheet section total
The system SHALL classify each holding block by the "Totale ..." section-total row that closes it, using word-boundary matches (so "Obbligazioni" does not read as "Azioni"): "Azioni" → EQUITY, "ETF"/"ETC"/"ETN" → ETF, "Titoli di stato"/"Obbligazioni" → BOND. Bond %-of-nominal price normalization applies to BOND rows regardless of section; EQUITY and ETF rows keep per-unit prices.

#### Scenario: Azioni section holdings become EQUITY
- **WHEN** a patrimonio sheet contains a "Totale Azioni" section with ENEL (ISIN IT0003128367, quantity 1.000, fiscal price 6,245266 €, fiscal value 6.245,27) above the total
- **THEN** the holding's asset_class is "EQUITY" with price_per_unit 6.245266 (per unit, not divided by 100)

#### Scenario: Titoli di stato section stays BOND
- **WHEN** a "Totale Titoli di stato" section holds a BTP row (quantity 10.000, fiscal price 101,039081, fiscal value 10.103,91)
- **THEN** the holding's asset_class is "BOND" with price_per_unit 1.01039081

#### Scenario: ETF and ETC/ETN sections stay ETF
- **WHEN** "Totale ETF" and "Totale ETC/ETN" sections hold fund/ETC rows (e.g. IE00B1YZSC51, IE00B579F325)
- **THEN** those holdings keep asset_class "ETF" with per-unit prices

### Requirement: Fall back to per-row heuristics without a recognized section
The system SHALL classify a holding whose section total matches none of the known patterns (or that has no section total) by the per-row heuristic: fiscal-value bond check, then bond description prefix, otherwise ETF.

#### Scenario: Unrecognized section falls back to the row heuristic
- **WHEN** a holding appears under a section total that matches none of the known patterns
- **THEN** its class is decided by the fiscal-value bond check and bond description prefix, defaulting to ETF as before

### Requirement: Asset exchange set from the classified asset class
The system SHALL store the Borsa Italiana market segment on each snapshot-created Asset as exchange: "MOT" for BOND, "ETFPLUS" for ETF, and "MTA" for EQUITY (and any other non-bond, non-ETF class).

#### Scenario: Equity holding creates an MTA asset
- **WHEN** a snapshot holding classified EQUITY (ISIN IT0003128367) is confirmed
- **THEN** the Asset row has asset_class="EQUITY" and exchange="MTA"

#### Scenario: Bond and ETF holdings keep their segments
- **WHEN** BOND and ETF holdings are confirmed from the same snapshot
- **THEN** their Asset rows have exchange "MOT" and "ETFPLUS" respectively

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
