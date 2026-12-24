# api-security Specification

## Purpose

Defines who can reach the API and its supporting services: which routes are public, how account ownership is enforced, and which unsafe configurations are refused.

## Requirements

### Requirement: API routes require authentication by default
Every API route SHALL reject requests without a valid access token with HTTP 401, except registration, login, the tax jurisdiction list, the health check, the root message and the API documentation.

#### Scenario: Protected route without a token
- **WHEN** any route outside the public list is called without a token
- **THEN** the response is HTTP 401 and no data is read or written

#### Scenario: Public route without a token
- **WHEN** the health check is called without a token
- **THEN** the response is HTTP 200

#### Scenario: New route forgets authentication
- **WHEN** a route is added without authentication and is not on the public list
- **THEN** the automated test suite fails and names that route

### Requirement: Import endpoints verify account ownership
Every import endpoint that receives an account id SHALL respond with HTTP 404 when the account does not exist or belongs to another user, for preview as well as for confirmation.

#### Scenario: Confirm into another user's account
- **WHEN** user B confirms a bank import using user A's account id
- **THEN** the response is HTTP 404 and nothing is saved

#### Scenario: Preview against another user's account
- **WHEN** user B previews a bank statement or an Intesa snapshot using user A's account id
- **THEN** the response is HTTP 404 and reveals nothing about user A's transactions

### Requirement: Unsafe secrets prevent startup
The backend SHALL refuse to start when the token-signing secret or the encryption key is missing, shorter than 32 characters, or equal to a placeholder published in the repository, in every environment.

#### Scenario: Placeholder secret
- **WHEN** the backend starts with a signing secret that was published in an earlier `.env.example`
- **THEN** startup fails with a message naming the setting and how to generate a value, without printing the current value

#### Scenario: Valid secrets
- **WHEN** both secrets are unique values of at least 32 characters
- **THEN** the backend starts normally

### Requirement: First-time setup generates secrets
Creating the environment file through the project's setup command SHALL write random values for the signing secret and the encryption key, and SHALL NOT change an existing environment file.

#### Scenario: Fresh checkout
- **WHEN** `make serve` runs without a `.env` file
- **THEN** `.env` is created with two different random secrets and the backend starts

#### Scenario: Existing environment file
- **WHEN** `make serve` runs with a `.env` file present
- **THEN** the file is left unchanged

### Requirement: Supporting services are local by default
The database, cache and task monitor SHALL be reachable only from the host machine unless the operator explicitly sets another bind address.

#### Scenario: Default configuration
- **WHEN** the stack runs with default settings
- **THEN** another machine on the network cannot connect to the database, cache or task monitor, and the host still can

#### Scenario: Explicit override
- **WHEN** the operator sets `INFRA_BIND_HOST` to another address
- **THEN** the three services listen on that address
