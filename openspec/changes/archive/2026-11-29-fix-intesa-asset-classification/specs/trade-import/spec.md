# Spec Delta

## ADDED Requirements

### Requirement: Classify trades by execution venue (sede)
The system SHALL set each imported trade's asset_class from its "Sede di Esecuzione" venue: venues containing MOT, HMTF, TIT.STATO or BOND are BOND; venues containing ETF (e.g. "IT ETFP ETF") are ETF; venues containing MTA or AZION are EQUITY. If the venue is unrecognized, the bond-description prefix decides BOND, otherwise the trade defaults to ETF. Bond trades keep price normalized from % of nominal (/100); ETF and EQUITY trades keep the per-unit price.

#### Scenario: MTA equity trade classified as EQUITY
- **WHEN** a trade confirmation with "Sede di Esecuzione: IT MTA Azioni" for ISIN IT0003128367 (ENEL) at PREZZO 9,362000 is imported
- **THEN** the trade's asset_class is "EQUITY" and price_per_unit is 9.362 (per unit, not divided by 100)

#### Scenario: ETFPlus trade classified as ETF
- **WHEN** a trade confirmation with "Sede di Esecuzione: IT ETFP ETF" for ISIN IE00B1YZSC51 at PREZZO 39,640000 is imported
- **THEN** the trade's asset_class is "ETF" and price_per_unit is 39.64

#### Scenario: MOT government bond classified as BOND
- **WHEN** a trade confirmation with "Sede di Esecuzione: IT MOT TIT.STATO CLEAN" for a BTP ISIN at PREZZO 100,000000 is imported
- **THEN** the trade's asset_class is "BOND" and price_per_unit is 1.0

### Requirement: Asset exchange set from the classified asset class
The system SHALL store the Borsa Italiana market segment on the created Asset as exchange: "MOT" for BOND, "ETFPLUS" for ETF, and "MTA" for EQUITY (and any other non-bond, non-ETF class).

#### Scenario: Equity trade creates an MTA asset
- **WHEN** an EQUITY trade for ISIN IT0003128367 is confirmed
- **THEN** the Asset row has asset_class="EQUITY" and exchange="MTA"

#### Scenario: ETF trade keeps the ETFPLUS exchange
- **WHEN** an ETF trade for ISIN IE00B1YZSC51 is confirmed
- **THEN** the Asset row has asset_class="ETF" and exchange="ETFPLUS"

### Requirement: Re-imported trade corrects a stale asset classification
The system SHALL, when an Asset for the trade's ISIN already exists, update its asset_class and exchange to the values classified from the trade's venue when they differ; it SHALL NOT create a duplicate Asset, and SHALL NOT overwrite a non-null exchange with null.

#### Scenario: Re-imported MTA trade fixes a stale ETF asset
- **WHEN** an "IT MTA Azioni" trade for ISIN IT0003128367 is imported while the Asset for that ISIN still has asset_class="ETF", exchange="ETFPLUS"
- **THEN** the existing Asset row is updated to asset_class="EQUITY", exchange="MTA"
