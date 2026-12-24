# Design

## Context

See proposal.md for motivation. Constraints found in the code:

- `Settings` is created when modules are imported, including by unit tests that have no `.env`.
- `make serve` copies `.env.example` to `.env`, so a first run currently uses the published placeholders. Two of them are exactly 32 characters, so a length check alone is not enough.
- `transactions.import_hash` is unique across all accounts. The bank importer's hash does not include the account; the CSV importer already solves this by scoping it (`_scoped_import_hash`).
- `_cash_balance_eur` subtracts withdrawals, so it expects positive amounts.
- `_decrypt` is duplicated in five connectors and only decodes bytes. All credential rows have `encryption_key_id = "default"`.

## Goals / Non-Goals

**Goals:**
- Close the three findings with the least new code.
- Let existing installations upgrade without reconnecting brokers.

**Non-Goals:**
- Key rotation with several active keys, or an external key service.
- Changing how bank statements are parsed.

## Decisions

### 1. Authentication stays per route, with a test that covers every route
Handlers keep `Depends(get_current_user)`, as in the other routers. A test walks `app.routes`, calls each one without a token, and expects 401 unless the route is on an explicit public list.

*Alternative:* one dependency on every `include_router`. It would run beside the per-handler dependency that already supplies the user, and would still need exceptions for login and registration.

### 2. Bank import moves under `/api/v1`
The router drops its own prefix and is mounted like the others. The frontend's shared client adds `/api/v1`, so the page only needs `/bank-import/...`. The old path gets no alias because nothing working uses it.

### 3. Duplicate hashes are scoped on the server
The client keeps receiving the plain row hash. Upload and confirm both compare and store `sha256(account_id|hash)`, using one helper shared with the CSV importer. Stored amounts are absolute values, `source` is `BANK_IMPORT`, and the user's cache is cleared after saving.

### 4. Fernet encryption in `shared/crypto.py`
`encrypt_secret` and `decrypt_secret` use Fernet with a key derived as SHA-256 of `ENCRYPTION_KEY`, so any string of 32 or more characters works. Fernet also detects tampering and wrong keys. The five `_decrypt` copies are removed.

*Alternative:* raw AES-GCM. It needs our own nonce and format handling for no benefit here.

### 5. `encryption_key_id` marks the format
`default` means legacy plaintext and `fernet-v1` means encrypted. The migration converts only `default` rows, which makes it safe to repeat. The application never falls back to reading plaintext, because a silent fallback would hide a skipped migration.

The migration follows revision `20261218_01`. Its downgrade decrypts the rows and restores the `default` marker.

### 6. Secrets are checked at startup, not at import
The check runs in the FastAPI lifespan and in `shared/crypto.py`, so workers and migrations cannot encrypt with an unsafe key and unit tests need no `.env`. It applies in every environment because `ENVIRONMENT` defaults to `development` and is rarely changed.

### 7. The Makefile generates secrets
`.env.example` leaves both secrets empty, and `ensure-env` fills them with `openssl rand -hex 32` when it creates `.env`. Compose uses `${VAR:?message}` instead of fallback secrets, so running Compose directly also fails clearly.

### 8. Loopback binding with one override
The Postgres, Redis and Flower ports use `${INFRA_BIND_HOST:-127.0.0.1}`. Backend and frontend ports stay unchanged because the README documents opening the app from other devices.

## Risks / Trade-offs

- [`ENCRYPTION_KEY` is lost] → Credentials cannot be recovered, only re-entered. The README says to back the key up separately from the database.
- [Old dumps and backups still contain plaintext keys] → The README tells users to replace broker keys after upgrading and delete old dumps.
- [Remote database access stops working] → `INFRA_BIND_HOST` restores it; the README says this exposes the services to that network.
- [An existing `.env` has weak secrets] → Startup explains what to set. Changing the signing secret logs everyone out.
- [The database was created at startup and has no Alembic version] → `alembic upgrade head` would replay old migrations. The README covers checking `alembic current` and stamping `20261218_01` first.

## Migration Plan

1. Back up the database.
2. Set a strong `ENCRYPTION_KEY` before migrating. Credentials are still plaintext then, so changing it is harmless.
3. Check `alembic current`; if it is empty on an existing database, stamp `20261218_01`.
4. Run `alembic upgrade head`, then restart the stack with the new Compose file.
5. Sync one connected account, then replace the broker API keys and delete old dumps.

**Rollback:** downgrade to `20261218_01` with the same `ENCRYPTION_KEY`, then restore the previous code. The order matters because the old code cannot read encrypted rows.
