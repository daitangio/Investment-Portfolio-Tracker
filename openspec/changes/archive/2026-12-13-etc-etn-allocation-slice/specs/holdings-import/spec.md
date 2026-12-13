# Spec Delta

## MODIFIED Requirements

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

## ADDED Requirements

### Requirement: One-off backfill reclassifies existing ETC assets
The system SHALL provide a runnable backfill script that updates existing Asset rows whose asset_class is "ETF" and whose name matches the ETC/ETN heuristic to asset_class "ETC" (keeping exchange "ETFPLUS"), leaving all other assets untouched.

#### Scenario: Backfill reclassifies Invesco Physical Gold
- **WHEN** the backfill script runs against a database containing an ETF asset named "INVESCO PHYSICAL GOLD" and an ETF asset named "IWDA" (an equity ETF)
- **THEN** only the Invesco asset is updated to asset_class "ETC"; the IWDA asset keeps "ETF"
