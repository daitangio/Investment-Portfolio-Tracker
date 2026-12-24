# frontend-dependencies Specification

## Purpose

Defines how the frontend's third-party packages are pinned, kept on supported versions and checked for known vulnerabilities.

## Requirements

### Requirement: Frontend installs are reproducible
The exact version of every frontend package SHALL be recorded in the repository, and the Docker image and the automated checks SHALL install exactly those versions.

#### Scenario: Two installs of the same commit
- **WHEN** the frontend is installed twice from the same commit, with a new package version released in between
- **THEN** both installs contain the same package versions

#### Scenario: Manifest and recorded versions disagree
- **WHEN** a dependency is changed without updating the recorded versions
- **THEN** the image build and the automated checks fail instead of choosing versions themselves

### Requirement: Supported runtime and framework
The frontend SHALL run on a Node.js release line and a web framework release line that still receive security fixes from their maintainers.

#### Scenario: Version check
- **WHEN** the Node.js and framework versions in the running frontend container are compared with their maintainers' published support schedules
- **THEN** neither is past its end-of-support date

### Requirement: Known vulnerabilities fail the checks
The automated checks SHALL fail when an installed frontend package, including development tools, has a known advisory of high or critical severity.

#### Scenario: High-severity advisory
- **WHEN** a recorded package version has a published advisory of high severity
- **THEN** the frontend checks fail and name the package and the advisory

#### Scenario: Low-severity advisory
- **WHEN** the only advisories are of low or moderate severity
- **THEN** they are listed in the output and the checks do not fail because of them

### Requirement: Updates are proposed automatically
The repository SHALL be configured to propose frontend package updates at least weekly, based on newly released versions and not only on published advisories.

#### Scenario: Fix released before its advisory reaches the audit database
- **WHEN** a new framework version fixes a vulnerability that the vulnerability check does not know yet
- **THEN** an update to that version is still proposed

### Requirement: Only used packages are installed
The frontend manifest SHALL list only packages that the source code, the build or the type check uses.

#### Scenario: Unused package
- **WHEN** the manifest is compared with the frontend source and build configuration
- **THEN** every listed package is used by at least one of them, or is required by a package that is
