# continuous-integration Specification

## Purpose

Defines the automated checks that protect authentication, data ownership, the database schema and the frontend's types on every change.

## Requirements

### Requirement: Checks run on every change
Pushes to `main` and all pull requests SHALL run the backend tests, the migration checks and the frontend type check, and SHALL be reported as failed when any of them fails.

#### Scenario: Failing test
- **WHEN** a pull request breaks a backend test
- **THEN** its checks are reported as failed

#### Scenario: Model changed without a migration
- **WHEN** a pull request changes a database model without adding a migration
- **THEN** the migration check fails and lists the difference

### Requirement: Checks need no secrets or external providers
The checks SHALL pass without repository secrets and without calling price, exchange-rate or AI providers.

#### Scenario: Pull request from a fork
- **WHEN** checks run for a fork without access to secrets
- **THEN** they run completely and can pass

### Requirement: Login and ownership are tested through the API
The automated tests SHALL exercise registration, login and token validation, and SHALL verify that one user cannot read, change or delete another user's data, using HTTP requests against a real database.

#### Scenario: Invalid logins and tokens
- **WHEN** the tests use a wrong password, an expired token, an altered token or a deactivated user
- **THEN** each request is rejected with HTTP 401

#### Scenario: Another user's records
- **WHEN** user B requests, changes or deletes user A's accounts, transactions, advisor conversations or saved analyses
- **THEN** user A's data is neither returned nor changed

### Requirement: Local tests work without a database
The default local test command SHALL pass without a running database and SHALL report the database tests as skipped.

#### Scenario: No database available
- **WHEN** `make test` runs without a test database configured
- **THEN** unit tests run, database tests are reported as skipped, and the command succeeds
