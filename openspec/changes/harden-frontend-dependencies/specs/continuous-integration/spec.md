# Spec Delta

## MODIFIED Requirements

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
