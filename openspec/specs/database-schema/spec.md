# database-schema Specification

## Purpose

Defines how the database schema is created and upgraded, so that new and existing installations end up with the same schema and no upgrade happens unannounced.

## Requirements

### Requirement: Migrations build the complete schema
Applying all migrations to an empty database SHALL succeed and produce exactly the schema the application expects.

#### Scenario: Empty database
- **WHEN** all migrations are applied to an empty database
- **THEN** they succeed and a comparison with the application's models finds no differences

#### Scenario: Database at an earlier revision
- **WHEN** a database at any existing revision is upgraded to the latest
- **THEN** the upgrade succeeds and the comparison finds no differences

#### Scenario: Leftover tables
- **WHEN** a database that still has the unused `tax_lots` table is upgraded to the latest revision
- **THEN** the table is removed, all other data is unchanged, and the comparison finds no differences

### Requirement: Empty databases are set up at startup
The backend SHALL apply all migrations at startup when the database contains no tables.

#### Scenario: First run
- **WHEN** the stack starts for the first time
- **THEN** the schema is created, its revision is recorded, and a user can register

### Requirement: Existing databases are never upgraded silently
The backend SHALL refuse to start when an existing database is not at the latest revision, and SHALL explain how to back up and upgrade it.

#### Scenario: Pending migration
- **WHEN** the backend starts on a database that is one revision behind
- **THEN** startup fails with the current and required revisions and the backup and upgrade commands, and the database is unchanged

#### Scenario: Tables without a recorded revision
- **WHEN** the backend starts on a database that has tables but no recorded revision
- **THEN** startup fails with instructions for backing up, recording the revision, upgrading and then verifying the schema, and the database is unchanged

#### Scenario: Recording a revision does not skip encryption
- **WHEN** the operator follows those instructions on a database with broker credentials in plaintext
- **THEN** the credentials are encrypted and the schema comparison finds no differences

### Requirement: Backup and upgrade commands
The project SHALL provide one command to back up the database and one to upgrade it, both usable while the backend cannot start. Backups SHALL be excluded from version control.

#### Scenario: Upgrade while the backend is stopped
- **WHEN** the operator runs the backup command and then the upgrade command with the backend stopped
- **THEN** a backup file exists, the database is at the latest revision, and the backup does not appear in `git status`
