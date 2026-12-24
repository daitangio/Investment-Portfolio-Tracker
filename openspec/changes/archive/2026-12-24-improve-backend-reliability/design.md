# Design

## Context

See proposal.md for motivation. The migration findings were checked on a disposable Postgres 16:

- On an empty database, `alembic upgrade head` fails because the first migration references `users`.
- Starting from the October 2026 schema (commit `0526290`), the chain fails at `20261128_03`, which drops `tax_year_settings` after `20261128_01` already did.
- With that one drop made conditional, the chain reaches `20261218_01`, `alembic check` finds no differences, and a schema dump is identical to one from `create_all`.
- `20261223_01`, added since, encrypts broker credentials and leaves the schema unchanged. A database stamped at or after it without running it keeps them in plaintext.
- The real database is at `20261223_01`, but `alembic check` fails: it still has a `tax_lots` table, empty and used by no code, which `20261128_01` should have dropped.
- `alembic check` only works on a database at the latest revision.
- `alembic/script.py.mako` is missing, so `alembic revision` does not work.

Other constraints:

- All 37 assets in the real database are looked up on Borsa Italiana first, which answers 429 to fast requests. The daily task now waits one second between assets; live pricing has no pause.
- `alembic/env.py` calls `asyncio.run`, which cannot run inside the server's event loop, and its logging setup disables existing loggers.
- Many tests build `MarketDataService` with `__new__` and set `_http` and `_bond_segment_cache` themselves.
- Celery tasks and scripts run their own event loop, and an HTTP client cannot be shared between loops.
- `frontend/package-lock.json` is git-ignored, so CI cannot use `npm ci`.

## Goals / Non-Goals

**Goals:**
- One reliable path to the current schema for new and old databases.
- Faster portfolio loading without a new cache or background job.

**Non-Goals:**
- Changing the shape of successful API responses.
- Fixing the financial calculations found in the same review; they need their own change.
- Changing the short-lived HTTP clients used for AI, news and macro calls, which are already closed properly.

## Decisions

### 1. Add a baseline before the existing history
A new root revision, `20260811_00`, creates the schema of commit `0526290` without `tax_year_settings`. `20260811_01` then follows it, and `20261128_03` uses `DROP TABLE IF EXISTS`. Databases already at a later revision are unaffected.

A new last revision, `20261224_01`, runs `DROP TABLE IF EXISTS` for `tax_lots` and `tax_year_settings`, so databases with leftovers also match the models. Its downgrade does nothing. As `20261128_01` does today, it drops these tables without looking at their content; the backup covers that case.

*Alternative:* squash everything into one migration. It is shorter, but databases at older revisions could no longer upgrade, and existing specs require some of the migration steps it would delete.

### 2. Startup checks the schema and only creates it when empty
`shared/schema.py` compares the recorded revision with the latest one:

| Database | Action |
|---|---|
| No tables | Apply all migrations |
| At the latest revision | Start |
| Behind | Stop, show the backup and upgrade commands |
| Tables but no revision | Stop, show the backup, stamp, upgrade and check commands |

Migrations run in a worker thread, and `env.py` keeps existing loggers enabled.

A database without a revision is stamped at `20261218_01`, never at the latest one, so that `20261223_01` still encrypts its credentials. The order is stamp, upgrade, `alembic check`.

*Alternative:* always upgrade at startup. It is more convenient, but it changes financial data without a backup, against the current README procedure.

### 3. Backup and upgrade run in one-off containers
`make database_upgrade` uses `docker compose run --rm backend python -m alembic upgrade head`, because `exec` needs a running backend. `make database_backup` writes a dump to `backups/`. That folder is git-ignored, which matters because `make push` runs `git add -A`.

### 4. Remove the streaming and allocation endpoints
No client uses either. Working streaming would need support for six providers, and can return later as a `POST` endpoint. The allocation is already part of the `/analytics/` response, so a faster second endpoint would only add code to maintain.

### 5. Map provider errors in the advisor router
`ValueError` becomes 400 and `RuntimeError` becomes 502, as `/trading/analyze` already does. `httpx.TimeoutException` becomes 504 and other `httpx` transport errors become 502, both with fixed messages. The advisor page already displays the `detail` field.

### 6. Limited concurrency, lower for Borsa Italiana
`_get_batch_equity_prices` uses `asyncio.gather` with a semaphore of 6, the limit already used for historical prices. Price fetching does not touch the database session, so this is safe.

Inside it, `_borsa_italiana_page` allows 2 pages at a time per service object. It covers bonds, funds and shares, but not the chart service, whose history requests keep their own limit. The semaphore is created on first use, because tests build the service with `__new__`.

The page order (decision 7) comes first: it cuts most bonds from several requests to one, which helps more than concurrency and lowers the risk of refusals. The value 2 is a starting point, checked by counting `refused_requests` before and after. If refusals increase, it becomes 1.

*Alternative:* the daily task's pause and retry. It avoids refusals, but a page would wait more than 30 seconds for 37 assets.

### 7. Page types are reordered, not restricted
`borsa_type_segments` returns the suggested type followed by the others. The asset name is passed along in the existing `symbol_meta`. The type that worked is remembered per process instead of per request, and the Borsa chart token is kept the same way.

### 8. One shared HTTP client, passed in explicitly
`shared/http.py` provides the client for the API process, closed at shutdown. `MarketDataService` and `FXService` accept an optional `http` argument:

- **Given a client:** they use it, and `close()` leaves it open.
- **Without one:** they create and close their own, as today. Workers, scripts and existing tests keep working.

Code that runs inside API requests passes the shared client. Service objects stay per request, so the FX session cache cannot grow without limit.

### 9. API tests use Postgres and skip without it
The models use Postgres-only types, so SQLite is not an option. Tests run when `TEST_DATABASE_URL` is set and are skipped otherwise. They refuse a database whose name does not end in `_test`, build the schema with Alembic, and replace the cache and price providers with fakes.

### 10. One CI workflow with two jobs
- **Backend:** Python 3.14 and Postgres 16; installs `backend/requirements.txt`, applies migrations, runs `alembic check`, then all tests. CI fails if the database tests are skipped.
- **Frontend:** Node 20, `npm install`, type check.

The workflow has read-only permissions and uses no secrets.

## Risks / Trade-offs

- [An existing installation stops at startup after updating] → The message contains the exact commands, and the README covers both cases.
- [The recorded revision is stamped on a schema that differs] → The instructions run `alembic check` right after the upgrade and say to restore the backup if it reports differences.
- [More simultaneous requests trigger provider rate limits] → Borsa Italiana has its own limit of 2, refusals are measured before and after, and stored prices remain the fallback.
- [A script outside this repository uses a removed endpoint] → Both removals are marked as breaking; `/analytics/` returns the allocation.
- [Trying more page types slows down bonds that have no page] → No worse than today, when live pricing already tries all types.
- [CI installs change over time without a lock file] → Accepted for now; committing the lock file is a separate decision.

## Migration Plan

1. Run `make database_backup`.
2. Install the new code and check the recorded revision. If the database has tables but no revision, stamp `20261218_01`.
3. Run `make database_upgrade`, then `alembic check`. If it reports differences, restore the backup.
4. Start the stack.

**Rollback:** run `alembic downgrade 20261223_01`, then restore the previous code, which does not know `20261224_01`. The dropped tables are not needed by it.
