# dashboard-allocation Specification

## Purpose
Defines what the dashboard allocation pie displays: which slices it contains, how slice percentages are computed, and how the cash slice is derived from the portfolio summary.

## Requirements

### Requirement: Allocation pie shows asset-class slices plus a cash slice
The dashboard allocation pie SHALL render one slice per asset class present in the portfolio holdings, plus a `Cash` slice when the portfolio summary reports a positive cash balance. All slice percentages SHALL be computed against the denominator of total holdings market value plus cash balance, so the slices sum to 100%.

#### Scenario: Portfolio with cash shows Cash slice
- **WHEN** the portfolio summary reports holdings totaling 80,000 in market value and a cash_balance of 20,000
- **THEN** the pie contains a `Cash` slice of 20.0% and each asset-class slice equals its market value / 100,000 × 100

#### Scenario: Zero cash balance leaves the pie unchanged
- **WHEN** the portfolio summary reports a cash_balance of 0
- **THEN** the pie contains only asset-class slices with percentages relative to holdings market value alone

### Requirement: Cash slice is labeled Cash
The cash slice SHALL be labeled `Cash` in the pie tooltip and in the legend, and SHALL use a distinct color from the asset-class palette entries assigned to it.

#### Scenario: Legend lists Cash with its percentage
- **WHEN** the pie includes the cash slice
- **THEN** the legend shows a `Cash` row with the same percentage and color as the pie slice

### Requirement: Non-positive cash balance adds no slice
The system SHALL treat a zero or negative cash balance as no cash slice: the `Cash` slice SHALL be omitted and asset-class percentages SHALL be computed against holdings market value alone.

#### Scenario: Withdrawals exceed deposits
- **WHEN** the portfolio summary reports a negative cash_balance
- **THEN** no `Cash` slice is rendered and the pie is identical to the no-cash case

### Requirement: Secondary metrics row shows current cash instead of the tax split
The dashboard's secondary metrics row SHALL contain a `Cash` card displaying the portfolio summary's `cash_balance` formatted in the display currency, subtitled as net deposits (DEPOSIT − WITHDRAWAL). The former `Tax Split` (ST/LT realized) card SHALL NOT be rendered on the dashboard.

#### Scenario: Cash card shows the net deposit value
- **WHEN** the portfolio summary reports a cash_balance of 7,500 displayed in EUR
- **THEN** the secondary metrics row contains a Cash card valued 7,500 EUR and no Tax Split card

#### Scenario: Zero cash still renders the card
- **WHEN** the portfolio summary reports a cash_balance of 0
- **THEN** the Cash card is still rendered with a zero value in the display currency

### Requirement: Pie is scoped to the dashboard summary in display currency
The allocation pie SHALL use the same display currency and account selection as the rest of the dashboard, taking its inputs from the portfolio summary response for the currently selected period and currency.

#### Scenario: Currency switch re-renders percentages
- **WHEN** the user switches the display currency on the dashboard
- **THEN** the pie re-renders from the summary in the new currency, including the cash slice computed from that summary's cash_balance
