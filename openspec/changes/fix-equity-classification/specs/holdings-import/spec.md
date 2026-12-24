# Spec Delta

## ADDED Requirements

### Requirement: One-off repair restores shares stored as ETFs
The system SHALL provide a repair script that finds assets stored as ETF whose most recent portfolio-import record says EQUITY, and sets them to EQUITY with exchange MTA. It SHALL only list them by default and change data only when asked to apply. It SHALL leave every other asset unchanged.

#### Scenario: Dry run
- **WHEN** the script runs without the apply option and ENEL is stored as ETF with a portfolio-import record saying EQUITY
- **THEN** ENEL is listed and no data changes

#### Scenario: Apply
- **WHEN** the script runs with the apply option
- **THEN** ENEL becomes EQUITY with exchange MTA, an ETF recorded as ETF by the portfolio import is unchanged, and the owners' cached portfolio data is cleared

#### Scenario: Nothing left to repair
- **WHEN** the script is applied a second time
- **THEN** it reports that no assets need repair and changes nothing

## MODIFIED Requirements

### Requirement: Fall back to per-row heuristics without a recognized section
The system SHALL classify a holding whose section total matches none of the known patterns (or that has no section total) by the per-row heuristic: fiscal-value bond check, then bond description prefix; otherwise the class is a guess: EQUITY for an Italian ISIN (IT...), and ETF (or ETC when the description matches the ETC/ETN heuristic) for any other ISIN.

#### Scenario: Unrecognized section falls back to the row heuristic
- **WHEN** a holding appears under a section total that matches none of the known patterns
- **THEN** its class is decided by the fiscal-value bond check and bond description prefix, and otherwise guessed from the ISIN country

#### Scenario: Italian share under an unrecognized section
- **WHEN** ENEL (ISIN IT0003128367), priced per unit, appears under an unrecognized section
- **THEN** its class is "EQUITY", marked as a guess in the preview

### Requirement: Re-import corrects a stale asset classification
The system SHALL, when an Asset for the ISIN already exists, update its asset_class and exchange to the freshly imported values when they differ (a holding previously imported as ETF/ETFPLUS becomes EQUITY/MTA on re-import); it SHALL NOT create a duplicate Asset, and SHALL NOT overwrite a non-null exchange with null. A class that is a guess SHALL NOT change the asset_class or exchange of an existing Asset.

#### Scenario: Re-imported ENEL asset corrected in place
- **WHEN** a snapshot with ENEL (IT0003128367) classified EQUITY/MTA is confirmed for an account whose Asset IT0003128367 still has asset_class="ETF", exchange="ETFPLUS"
- **THEN** the existing Asset row is updated to asset_class="EQUITY", exchange="MTA" and no new Asset row is created

#### Scenario: Guess does not replace a known class
- **WHEN** a holding whose class is marked as a guess is confirmed for an ISIN whose Asset already exists
- **THEN** the holding is saved and the Asset keeps its asset_class and exchange

#### Scenario: Confirm request without the guess mark
- **WHEN** a confirm request omits the guess mark for a holding
- **THEN** the request is accepted and the class is treated as reliable, as before
