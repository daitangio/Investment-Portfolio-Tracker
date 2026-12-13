# Spec Delta

## ADDED Requirements

### Requirement: ETC holdings render as an ETC/ETN slice
The dashboard allocation pie SHALL render one slice labeled `ETC/ETN` for all holdings whose `asset_class` is `ETC`, with its percentage computed against the same denominator (total holdings market value plus cash) as every other asset-class slice, so the slices still sum to 100%.

#### Scenario: Portfolio holding an ETC shows an ETC/ETN slice
- **WHEN** the portfolio summary contains a holding with asset_class `ETC` (e.g. INVESCO PHYSICAL GOLD) worth 10,000 in market value, other holdings worth 70,000 and cash_balance 20,000
- **THEN** the pie contains an `ETC/ETN` slice of 10.0% alongside the other asset-class slices and the `Cash` slice of 20.0%

#### Scenario: Slice label is ETC/ETN in tooltip and legend
- **WHEN** the pie includes an `ETC` slice
- **THEN** the tooltip and the legend row display the label `ETC/ETN` (not the raw class string `ETC`), with the same percentage and color as the pie slice

#### Scenario: No ETC holdings means no ETC/ETN slice
- **WHEN** the portfolio summary contains no holding with asset_class `ETC`
- **THEN** no `ETC/ETN` slice is rendered and the pie is identical to the current behavior

### Requirement: Pie and legend are ordered from largest to smallest slice
The dashboard allocation pie SHALL order its slices — and the legend rows — by percentage descending, so the largest slice comes first in both the chart and the legend.

#### Scenario: Legend lists slices in descending order
- **WHEN** the allocation percentages are ETF 55.5%, EQUITY 30.0%, ETC/ETN 10.0% and Cash 4.5%
- **THEN** the legend rows appear in the order ETF, EQUITY, ETC/ETN, Cash
