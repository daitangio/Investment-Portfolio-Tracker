# tax-page Specification

## Purpose
Provides a generic Tax page at `/dashboard/tax` that hosts one panel per tax jurisdiction, with a calendar-year selector, so additional jurisdictions can be added later without restructuring the page. The first implemented panel is Italy (see `italy-tax`); jurisdictions without an implementation render a placeholder. The page is reachable from the sidebar.

## Requirements

### Requirement: Tax page exists at /dashboard/tax
The frontend SHALL expose a page at `/dashboard/tax`, listed in the sidebar under the Portfolio section with label "Tax", that renders the tax shell for authenticated users.

#### Scenario: Sidebar shows Tax entry
- **WHEN** an authenticated user views any dashboard page
- **THEN** the sidebar contains a "Tax" navigation item linking to `/dashboard/tax`

#### Scenario: Tax page loads the shell
- **WHEN** the user navigates to `/dashboard/tax`
- **THEN** the page renders a calendar-year selector (default: current year) and a jurisdiction tab bar without errors

### Requirement: Jurisdiction tabs route to panels
The tax shell SHALL render one tab per jurisdiction returned by `GET /api/v1/tax/jurisdictions`. The tab whose code matches the user's `tax_country` (default `"IT"` when unset) SHALL be selected by default. Jurisdictions flagged `available: false` SHALL render a "not yet available" placeholder instead of a panel.

#### Scenario: Italy tab selected by default for an Italian user
- **WHEN** `GET /api/v1/tax/jurisdictions` returns `[{code: "IT", label: "Italy", available: true}]` and the user's `tax_country` is `"IT"`
- **THEN** the Italy panel is rendered by default

#### Scenario: Unavailable jurisdiction shows placeholder
- **WHEN** the jurisdictions list contains `{code: "AU", label: "Australia", available: false}` and the user selects that tab
- **THEN** a placeholder message is shown and no panel API calls are made for AU

### Requirement: Year selector scopes all panel data
The calendar-year selector SHALL pass the selected `year` as a query parameter to every tax API call made by the active panel, and changing the year SHALL refetch the panel data.

#### Scenario: Changing the year refetches
- **WHEN** the user switches the year selector from 2026 to 2025 on the Italy panel
- **THEN** all panel queries are re-issued with `year=2025`
