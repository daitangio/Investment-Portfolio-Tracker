# Tasks

## 1. Migrations

- [ ] 1.1 Add `alembic/script.py.mako`; verify `alembic revision` creates a valid file in a temporary copy.
- [ ] 1.2 Add the baseline `20260811_00` from the models at commit `0526290` without `tax_year_settings`, point `20260811_01` at it, and make the second `tax_year_settings` drop conditional; verify on a disposable Postgres that `alembic upgrade head` succeeds from empty and `alembic check` reports no differences.
- [ ] 1.3 Verify the upgrade from existing revisions: start databases at `20260811_01`, `20261128_02` and `20261218_01`, upgrade each, and confirm `alembic check` reports no differences.

## 2. Startup and upgrade commands

- [ ] 2.1 Add `shared/schema.py`, replace `create_all` in `main.py`, and keep existing loggers enabled in `alembic/env.py`; verify tests cover the four database states in design.md, and that a first run on an empty database starts, logs normally and accepts a registration.
- [ ] 2.2 Add `make database_backup`, change `make database_upgrade` to a one-off container, and git-ignore `backups/`; verify both work with the backend stopped, the dump restores into an empty database, and `git status` does not list it.
- [ ] 2.3 Update `README.md` and the `create_all` note in `AGENTS.md` with the upgrade and stamping steps; verify each command runs as written on a disposable database.

## 3. Advisor errors

- [ ] 3.1 Remove `/advisor/chat/stream` and its imports; verify the route returns 404 and the backend tests pass.
- [ ] 3.2 Map provider failures to 400, 502 and 504 in the chat endpoint; verify router tests cover a missing key, an unknown provider, a rate limit, a timeout and a failed connection, and that messages contain no keys or addresses.
- [ ] 3.3 Verify with tests that a failed first message saves no conversation and a failed later message leaves the stored messages unchanged.

## 4. Shared HTTP client

- [ ] 4.1 Add `shared/http.py`, close the client at shutdown, and accept an optional client in `MarketDataService` and `FXService`; verify tests show a shared client stays open after `close()` and an owned one is closed.
- [ ] 4.2 Pass the shared client everywhere these services are created during API requests, including the portfolio, analytics, tax and import code, and replace direct `_http.aclose()` calls with `close()`; verify a test makes 50 summary requests and creates one client.
- [ ] 4.3 Delete the unused `services/dividend_service.py`; verify no imports remain and the backend tests pass.

## 5. Faster prices and allocation

- [ ] 5.1 Price uncached holdings concurrently with a limit of 6; verify a test with delayed fake providers shows overlap, never more than 6 at once, and one failure not affecting the others.
- [ ] 5.2 Return all bond page types with the suggested one first, pass the asset name to live pricing, and remember the working type and chart token per process; verify tests cover the three scenarios in the `bond-market-data` delta, update the existing `borsa_type_segments` assertions, and reset the shared state between tests.
- [ ] 5.3 Treat example provider keys as missing for Polygon and CoinGecko; verify a test shows no request is sent with an example key.
- [ ] 5.4 Compute `/analytics/allocation` from the portfolio summary only; verify a test shows no history request and the same response as before for a sample portfolio.
- [ ] 5.5 Measure an uncached portfolio summary before and after on the same portfolio; verify the times and the number of provider requests are recorded in `LOG.md`.

## 6. API tests and CI

- [ ] 6.1 Add the database test setup that uses `TEST_DATABASE_URL`, refuses names not ending in `_test`, and skips when unset; verify `make test` passes without a database and reports the skipped tests.
- [ ] 6.2 Add API tests for registration, login, wrong password, expired and altered tokens, and a deactivated user; verify they pass against a disposable Postgres.
- [ ] 6.3 Add two-user tests for accounts, transactions, advisor conversations and saved analyses, covering read, change and delete where available; verify that removing one ownership filter temporarily makes a test fail.
- [ ] 6.4 Add `.github/workflows/ci.yml` as described in design.md, using current versions of the official actions; verify the backend steps pass in a clean Python 3.14 environment with only `backend/requirements.txt` installed, adding any missing test dependency.
- [ ] 6.5 Document the test database and CI in `README.md` and `AGENTS.md`; verify the documented local command runs the database tests.

## 7. Integration checks

- [ ] 7.1 Run `make test`, `make type-check` and `openspec validate improve-backend-reliability --strict`; verify all pass.
- [ ] 7.2 Human task: back up and upgrade the real installation, open the dashboard and advisor, and confirm that holdings and prices look right before committing.
- [ ] 7.3 Human task: push the branch and confirm that both CI jobs pass on GitHub.
