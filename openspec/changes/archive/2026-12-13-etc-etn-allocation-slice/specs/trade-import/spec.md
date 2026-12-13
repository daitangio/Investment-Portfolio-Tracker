# Spec Delta

## MODIFIED Requirements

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
