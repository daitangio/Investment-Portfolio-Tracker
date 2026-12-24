# broker-credentials Specification

## Purpose

Defines how broker and exchange credentials are protected in storage, used during synchronization, and carried over from earlier versions that stored them in plaintext.

## Requirements

### Requirement: Broker credentials are encrypted at rest
The system SHALL encrypt broker and exchange keys, secrets, tokens and query ids before storing them, using a key that is not stored in the database.

#### Scenario: Connecting an exchange
- **WHEN** a user saves an exchange API key and secret
- **THEN** the stored values do not contain the submitted text and decrypt to it with the configured key

#### Scenario: Updating a connection
- **WHEN** a user saves new credentials for a provider that is already connected
- **THEN** the new values are stored encrypted and replace the old ones

### Requirement: Synchronization uses decrypted credentials
The system SHALL decrypt stored credentials only when contacting the provider and SHALL NOT include them in logs, error messages or API responses.

#### Scenario: Sync with stored credentials
- **WHEN** an account with encrypted credentials is synchronized
- **THEN** the provider receives the original key and secret

### Requirement: Undecryptable credentials fail clearly
When stored credentials cannot be decrypted, the system SHALL report a sync error asking the user to reconnect the account, and SHALL NOT contact the provider.

#### Scenario: Encryption key changed
- **WHEN** the encryption key was replaced after credentials were saved and a sync is triggered
- **THEN** the sync result is an error asking to reconnect the account and existing transactions are unchanged

### Requirement: Plaintext credentials are migrated
A database migration SHALL encrypt credentials stored in plaintext by earlier versions, SHALL leave already encrypted rows unchanged, and SHALL be reversible.

#### Scenario: Upgrade with existing connections
- **WHEN** the migration runs on a database with plaintext credentials
- **THEN** every credential is encrypted and accounts sync without being reconnected

#### Scenario: Unsafe key during migration
- **WHEN** the migration finds plaintext credentials and the encryption key is missing or unsafe
- **THEN** it stops with an explanation and changes nothing

#### Scenario: Unmigrated row is used
- **WHEN** a sync reads a credential that is still marked as plaintext
- **THEN** it fails with a message to run the database migration
