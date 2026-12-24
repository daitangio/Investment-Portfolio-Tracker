# Spec Delta

## ADDED Requirements

### Requirement: Imported trade records its venue and class
The system SHALL store with each imported trade the "Sede di Esecuzione" text as printed (null when absent), the class assigned to the trade and whether that class was a guess, and SHALL log a warning naming the venue when it is not recognized.

#### Scenario: Venue saved with the trade
- **WHEN** a trade confirmation with "Sede di Esecuzione: IT ETFP ETF" is imported
- **THEN** the saved transaction's raw data contains the venue "IT ETFP ETF" and the class "ETF", not marked as a guess

#### Scenario: Unrecognized venue is traceable
- **WHEN** a trade with the venue "XX UNKNOWN" is imported
- **THEN** the saved raw data contains "XX UNKNOWN", the class is marked as a guess, and the log contains a warning with that venue

## MODIFIED Requirements

### Requirement: Classify trades by execution venue (sede)
The system SHALL set each imported trade's asset_class from its "Sede di Esecuzione" venue: venues containing MOT, HMTF, TIT.STATO or BOND are BOND; venues containing MTA, EXM, EURONEXT MILAN or AZION are EQUITY; venues containing ETF (e.g. "IT ETFP ETF") are ETF unless the trade description matches the ETC/ETN heuristic (a standalone "ETC" or "ETN" token, or a physically-backed product name such as "PHYSICAL"), in which case the class is ETC. If the venue is missing or unrecognized, the trade is BOND when its description has a bond prefix or its printed amounts show a price in % of nominal; otherwise the class is a guess: EQUITY for an Italian ISIN (IT...), and ETF (or ETC by the same heuristic) for any other ISIN. Bond trades keep price normalized from % of nominal (/100); ETF, ETC and EQUITY trades keep the per-unit price.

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

#### Scenario: Euronext Milan trade classified as EQUITY
- **WHEN** a trade confirmation with "Sede di Esecuzione: IT EXM" for ISIN IT0003128367 (ENEL) is imported
- **THEN** the trade's asset_class is "EQUITY" and it is not marked as a guess

#### Scenario: Unrecognized venue with an Italian ISIN
- **WHEN** a trade for ISIN IT0003153415 (SNAM SPA) has a missing or unrecognized venue, no bond prefix, and printed amounts equal to quantity × price
- **THEN** the trade's asset_class is "EQUITY", marked as a guess

#### Scenario: Unrecognized venue with a foreign ISIN
- **WHEN** a trade for ISIN IE00B1YZSC51 has an unrecognized venue
- **THEN** the trade's asset_class is "ETF", marked as a guess

#### Scenario: Corporate bond on an unrecognized venue
- **WHEN** a trade has an unrecognized venue and no bond prefix, with quantity 5.000, PREZZO 97,951 and a price total of 4.897,55
- **THEN** the trade's asset_class is "BOND" with price_per_unit 0.97951, and it is not marked as a guess

### Requirement: Re-imported trade corrects a stale asset classification
The system SHALL, when an Asset for the trade's ISIN already exists, update its asset_class and exchange to the values classified from the trade's venue when they differ; it SHALL NOT create a duplicate Asset, and SHALL NOT overwrite a non-null exchange with null. A class that is a guess SHALL NOT change the asset_class or exchange of an existing Asset.

#### Scenario: Re-imported MTA trade fixes a stale ETF asset
- **WHEN** an "IT MTA Azioni" trade for ISIN IT0003128367 is imported while the Asset for that ISIN still has asset_class="ETF", exchange="ETFPLUS"
- **THEN** the existing Asset row is updated to asset_class="EQUITY", exchange="MTA"

#### Scenario: Guess does not replace a known class
- **WHEN** a trade with an unrecognized venue is imported for ISIN LU0274211480 or IT0003128367 while its Asset already has a class and exchange
- **THEN** the trade is saved and the Asset keeps its asset_class and exchange
