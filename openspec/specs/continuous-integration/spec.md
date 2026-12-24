# continuous-integration Specification

## Purpose

Defines the automated checks that protect authentication, data ownership, the database schema and the frontend's types on every change.

## Requirements

### Requirement: Checks run on every change
Pushes to `main` and all pull requests SHALL run the backend tests, the migration checks, the frontend build, the frontend type check and the frontend vulnerability check, and SHALL be reported as failed when any of them fails.

#### Scenario: Failing test
- **WHEN** a pull request breaks a backend test
- **THEN** its checks are reported as failed

#### Scenario: Model changed without a migration
- **WHEN** a pull request changes a database model without adding a migration
- **THEN** the migration check fails and lists the difference

#### Scenario: Frontend does not build
- **WHEN** a pull request updates a package so that the frontend no longer builds
- **THEN** its checks are reported as failed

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

### Requirement: Frontend source is linted
Pushes to `main` and all pull requests SHALL check the frontend source for likely bugs, including incorrect React hook usage, incomplete hook dependencies and unused code, and SHALL be reported as failed when there is any finding.

#### Scenario: Hook called conditionally
- **WHEN** a pull request adds a component that calls a React hook inside a condition
- **THEN** its checks are reported as failed, naming the file, the line and the rule

#### Scenario: Justified exception
- **WHEN** a finding is intentional and the line above it carries a comment that disables that rule
- **THEN** the finding is not reported

#### Scenario: Exception no longer needed
- **WHEN** a disabling comment no longer suppresses any finding
- **THEN** the comment itself is reported and the checks fail

### Requirement: Lint results are the same locally and in CI
A single local command SHALL run the frontend lint with the same rules and tool version as the automated checks.

#### Scenario: Lint before pushing
- **WHEN** `make lint` succeeds on a commit with the recorded package versions installed
- **THEN** the lint step passes in the automated checks for that commit
