# Spec Delta

## ADDED Requirements

### Requirement: Value-history series covers the full requested period despite late-listed holdings
The portfolio value-history series SHALL cover the full requested date range (subject to the existing earliest-transaction cap) even when some holdings have no price data before their listing date. A holding whose first available price is after the period start SHALL contribute to the series from the period start using its first available price for earlier days, and SHALL NOT cause days before its listing to be dropped from the series.

#### Scenario: Period includes days before a holding's listing
- **GIVEN** a portfolio with one holding listed since the period start and one bond first priced 45 days into a 3-month period
- **WHEN** the client requests the 3M portfolio value history
- **THEN** the returned series starts within the requested range at the same first date as if the late-listed bond were absent, and the late-listed bond's days before its first price use that first price

#### Scenario: Switching periods visibly changes the chart
- **GIVEN** a portfolio containing a holding listed mid-range
- **WHEN** the client switches the chart period from 1Y to 3M
- **THEN** the two responses cover different date ranges and point counts, so the chart visibly updates

### Requirement: Holdings without price history are excluded with re-normalized weights
When a holding has no price history for the entire requested range, the system SHALL exclude it from the value-history series and SHALL compute the remaining holdings' weights so they sum to 1 over the included holdings, rather than dropping days or leaving the excluded holding's weight as a gap.

#### Scenario: One holding fails all providers
- **GIVEN** a portfolio of three holdings where one has no price data from any provider
- **WHEN** the portfolio value history is computed
- **THEN** the series is built from the two priced holdings whose weights sum to 1, and the series range is unaffected by the unpriced holding

#### Scenario: All holdings fail
- **GIVEN** a portfolio where no holding has any price data in the range
- **WHEN** the portfolio value history is computed
- **THEN** the response contains an empty data list, as today
