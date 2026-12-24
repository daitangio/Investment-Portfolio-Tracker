# Spec Delta

## ADDED Requirements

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
