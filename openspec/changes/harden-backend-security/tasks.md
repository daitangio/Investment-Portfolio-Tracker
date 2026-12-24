# Tasks

## 1. Route authentication and ownership

- [x] 1.1 Add `backend/tests/test_api_security.py`, which calls every registered route without a token and expects 401 except for an explicit public list; verify it fails now and names only the bank import routes.
- [x] 1.2 Mount bank import at `/api/v1/bank-import`, require the current user on all three endpoints, and update the path note in `AGENTS.md`; verify the test from 1.1 passes.
- [x] 1.3 Return 404 for accounts the caller does not own in bank import upload and confirm and in the Intesa snapshot upload; verify tests cover a foreign and an unknown account for each endpoint and that nothing is saved.

## 2. Working bank import

- [x] 2.1 Move the account-scoped hash helper to a shared place and use it in the CSV importer and in bank upload and confirm; verify the existing CSV import tests still pass and new tests cover a repeated confirm and the same statement in two accounts.
- [x] 2.2 Fix the saved fields in confirm (owner, `transacted_at`, `source`, absolute amounts) and clear the user's cache after saving; verify tests cover a deposit, a withdrawal and an unselected row, and that the cash balance query returns +750 for +1,000 and -250.
- [x] 2.3 Change the two frontend URLs to `/bank-import/...`; verify `make type-check` passes and a CSV can be previewed and saved from the import page.

## 3. Startup secrets

- [x] 3.1 Add the secret check (missing, under 32 characters, or a placeholder from the code, `.env.example` or README) and call it at startup; verify tests cover each case, valid values, and that messages never contain the secret.
- [x] 3.2 Generate both secrets in `make ensure-env` and remove the fallback secrets from `docker-compose.yml`; verify that in a temporary checkout without `.env` two different values are written, a second run leaves the file unchanged, and `docker compose config` fails clearly when a secret is missing.
- [x] 3.3 Update the quick start and minimum `.env` section of `README.md`; verify that following it from a fresh checkout starts the backend.

## 4. Credential encryption

- [x] 4.1 Add `shared/crypto.py` with encrypt and decrypt functions; verify tests cover a round trip, a wrong key, altered data, a legacy plaintext marker and an unsafe key.
- [x] 4.2 Encrypt in both connect endpoints and set the `fernet-v1` marker, including the model default; verify tests show stored values never contain the submitted text for new and updated connections.
- [x] 4.3 Replace the five `_decrypt` copies in `services/sync_service.py` and turn decryption failures into a sync error asking to reconnect; verify tests cover a successful sync, a changed key and an unmigrated row, with no provider request in the last two.
- [x] 4.4 Add the Alembic data migration after `20261218_01` with a working downgrade; verify on a disposable Postgres that plaintext rows are encrypted, a second run changes nothing, an unsafe key aborts without changes, and downgrade restores the original bytes.
- [x] 4.5 Document the upgrade in `README.md`: backup, strong key, checking and stamping the revision, key backup, replacing broker keys, deleting old dumps, and rollback order; verify each documented command runs as written on a disposable database.

## 5. Network exposure

- [x] 5.1 Bind Postgres, Redis and Flower to `${INFRA_BIND_HOST:-127.0.0.1}` and document the variable in `.env.example` and `README.md`; verify `docker compose config` shows the loopback address by default and the override when set, and that `make dev-local` still connects.

## 6. Integration checks

- [x] 6.1 Run `make test`, `make type-check` and `openspec validate harden-backend-security --strict`; verify all pass.
- [ ] 6.2 Human task: on the real installation, follow the upgrade steps, sync one connected account and import one bank statement before committing.
