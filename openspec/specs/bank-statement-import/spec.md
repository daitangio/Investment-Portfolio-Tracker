# bank-statement-import Specification

## Purpose

Lets a user preview a bank or payment-platform statement and save selected rows as cash movements in one of their own accounts.

## Requirements

### Requirement: Statement preview saves nothing
`POST /api/v1/bank-import/upload` SHALL parse a CSV or Excel statement and return its rows with EUR amounts and duplicate counts, without saving transactions.

#### Scenario: Preview a supported statement
- **WHEN** a logged-in user uploads a supported statement
- **THEN** the response lists the parsed rows and no transaction is created

#### Scenario: Preview marks duplicates
- **WHEN** the user previews a statement whose rows were already saved in the selected account
- **THEN** those rows are counted as duplicates and not offered again

### Requirement: Confirmed rows become cash movements
`POST /api/v1/bank-import/confirm` SHALL save only the approved rows, as deposits for non-negative amounts and withdrawals for negative amounts, on the statement date and owned by the caller.

#### Scenario: Deposit and withdrawal
- **WHEN** the user confirms a row of +1,000 EUR and a row of -250 EUR
- **THEN** one deposit and one withdrawal are saved and the account's cash balance rises by 750 EUR

#### Scenario: Unselected rows
- **WHEN** the user approves one of three previewed rows
- **THEN** exactly one transaction is saved

#### Scenario: Dashboard after confirmation
- **WHEN** rows have been saved
- **THEN** the next portfolio summary includes them

### Requirement: Bank rows are deduplicated per account
The system SHALL skip a row already saved in the same account and SHALL allow the same row in a different account.

#### Scenario: Confirmed twice
- **WHEN** the same rows are confirmed twice for one account
- **THEN** the second response reports them as skipped and saves nothing

#### Scenario: Same statement in two accounts
- **WHEN** a statement is confirmed for two accounts of the same user
- **THEN** both confirmations succeed
