# Proposal

## Why

The bank import API accepts requests without a login, and broker API keys sit in plaintext in columns named `encrypted_*`. The app also starts with secrets published in this repository. Each one exposes real financial data to anyone who can reach the host or read a database dump.

## What Changes

- **BREAKING** Bank import moves from `/api/bank-import/*` to `/api/v1/bank-import/*`, requires a login, and only accepts accounts owned by the caller. No working client is affected: the import page already calls a path that does not exist (`/api/v1/api/bank-import/*`).
- Confirming a bank import works. Today any approved row crashes on invalid `Transaction` fields, and withdrawals would be stored with a negative EUR amount, which increases the cash balance.
- The Intesa snapshot preview rejects accounts the caller does not own. Today it reports duplicates against any account id.
- Every API route requires a login unless it is on a short public list, enforced by a test that covers future routes.
- Broker credentials are encrypted at rest with `ENCRYPTION_KEY`, and existing rows are encrypted by a migration.
- **BREAKING** The backend refuses to start when `JWT_SECRET_KEY` or `ENCRYPTION_KEY` is missing, shorter than 32 characters, or a published placeholder. `make serve` generates both when it creates `.env`.
- **BREAKING** Postgres, Redis and Flower listen on `127.0.0.1` by default. `INFRA_BIND_HOST` overrides this.

## Capabilities

### New Capabilities

- `api-security`: which routes are public, account ownership checks, startup secret validation, and network exposure of supporting services.
- `broker-credentials`: how broker and exchange credentials are stored, used and migrated.
- `bank-statement-import`: preview and confirmation of bank and payment-platform statements.

### Modified Capabilities

(none; the snapshot ownership rule is part of `api-security` and leaves the `holdings-import` requirements unchanged)

## Impact

- **Backend**: `main.py`, `config.py`, `routers/bank_import.py`, `routers/isp_import.py`, `routers/sync.py`, `services/sync_service.py`, `services/bank_import_service.py`, `shared/models.py`, a new `shared/crypto.py`, one Alembic data migration.
- **Frontend**: two URLs in `src/app/dashboard/import/page.tsx`.
- **Operations**: `docker-compose.yml`, `Makefile`, `.env.example`, `README.md`, `AGENTS.md`.
- **Dependencies**: none added; `cryptography` is already required.
- **Out of scope**: login rate limiting, password rules, open registration, key rotation, external key management.
